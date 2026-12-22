# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reduce and Remesh of a part of a mesh (mesh_region_core): numbers worked out by hand."""

import math
import unittest

import numpy as np

from fission180 import mesh_region_core as region


def grid_box(size=10.0, n=10):
    """A closed cube, each side an n x n grid (2 n n triangles): (points, facets, side of each)."""
    points, facets, sides, index = [], [], [], {}

    def at(p):
        key = tuple(round(c, 6) for c in p)
        if key not in index:
            index[key] = len(points)
            points.append(key)
        return index[key]

    step = size / n
    for side in range(6):
        axis, high = side // 2, side % 2
        for i in range(n):
            for j in range(n):
                quad = []
                for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    p = [0.0, 0.0, 0.0]
                    p[axis] = size if high else 0.0
                    p[(axis + 1) % 3], p[(axis + 2) % 3] = (i + a) * step, (j + b) * step
                    quad.append(at(p))
                if not high:
                    quad.reverse()
                facets += [(quad[0], quad[1], quad[2]), (quad[0], quad[2], quad[3])]
                sides += [side, side]
    return np.array(points), np.array(facets), np.array(sides)


def ball(n=4, radius=10.0):
    p = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], float)
    f = np.array([(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)])
    for _ in range(n):
        _keys, a, b, _count, side = region.edges_of(f, len(p))
        m = len(p) + side
        q = p[a] + p[b]
        p = np.vstack([p, q / np.linalg.norm(q, axis=1)[:, None]])
        f = np.vstack([np.column_stack([f[:, 0], m[:, 0], m[:, 2]]),
                       np.column_stack([m[:, 0], f[:, 1], m[:, 1]]),
                       np.column_stack([m[:, 2], m[:, 1], f[:, 2]]), m])
    return p * radius, f


def volume(p, f):
    return region._volume_under(p, f)


class RegionCase(unittest.TestCase):
    def assertClosed(self, p, f):
        u, v = f.reshape(-1), np.roll(f, -1, 1).reshape(-1)
        there = set(zip(u.tolist(), v.tolist()))
        self.assertEqual(len(there), len(u), "an edge is used twice the same way")
        self.assertTrue(all((b, a) in there for a, b in there), "an open edge")

    def assertOutsideKept(self, before, after, inside):
        """The faces outside the region come first, corner for corner the same."""
        p, f = before
        q, g = after
        out = f[~inside]
        self.assertTrue(np.array_equal(q[g[: len(out)]], p[out]))


class ReduceTest(RegionCase):
    def setUp(self):
        self.p, self.f, self.side = grid_box()
        self.top = self.side == 5

    def test_flat_top_to_the_fewest(self):
        # the top's rim has 4 x 10 corners, which stay: a polygon of 40 corners is 38 triangles
        q, g, tags = region.reduce_region(self.p, self.f, self.top, self.side, tolerance=0.01)
        self.assertEqual(int((tags == 5).sum()), 38)
        self.assertEqual(len(g), 1000 + 38)
        self.assertClosed(q, g)
        self.assertAlmostEqual(volume(q, g), 1000.0, places=6)
        self.assertOutsideKept((self.p, self.f), (q, g), self.top)

    def test_half(self):
        q, g, tags = region.reduce_region(self.p, self.f, self.top, self.side, target=100)
        self.assertEqual(int((tags == 5).sum()), 100)
        self.assertClosed(q, g)
        self.assertAlmostEqual(volume(q, g), 1000.0, places=6)

    def test_two_sides_keep_the_edge_between(self):
        # top and one wall: the edge between keeps its line but not its 9 middle corners. What is
        # left is an outline of 40 + 40 - 2 x 9 - 2 = 60 corners round both and one straight edge
        # between two of them: 60 - 2 = 58 triangles at best; a corner or two of the edge may stay (merged
        # into an end it would flatten a face against the rim there): 60, 62
        both = self.top | (self.side == 1)
        q, g, tags = region.reduce_region(self.p, self.f, both, self.side, tolerance=0.01)
        self.assertIn(int(((tags == 5) | (tags == 1)).sum()), (58, 60, 62))
        self.assertClosed(q, g)
        self.assertAlmostEqual(volume(q, g), 1000.0, places=6)

    def test_within_tolerance_on_a_ball(self):
        p, f = ball(5)
        inside = p[f].mean(axis=1)[:, 2] > 0
        q, g, _tags = region.reduce_region(p, f, inside, tolerance=0.02)
        self.assertLess(len(g), 0.8 * len(f))
        self.assertClosed(q, g)
        self.assertAlmostEqual(volume(q, g) / volume(p, f), 1.0, delta=0.01)

    def test_a_big_region_in_pieces(self):
        # the same answers when the region is worked on in pieces side by side
        p, f = ball(5)
        side = (p[f].mean(axis=1)[:, 0] > 0).astype(int)
        inside = p[f].mean(axis=1)[:, 2] > -5.0
        size, region.TILE = region.TILE, 700
        seen = []
        try:
            fine = region.reduce_region(p, f, inside, side, tolerance=0.02, progress=seen.append)
            few = region.reduce_region(p, f, inside, side, target=600)
            even = region.remesh_region(p, f, inside, side, edge=2.0, uniform=True)
        finally:
            region.TILE = size
        for name, (q, g, tags) in (("fine", fine), ("few", few), ("even", even)):
            with self.subTest(name):
                self.assertClosed(q, g)
                self.assertAlmostEqual(volume(q, g) / volume(p, f), 1.0, delta=0.012)
                self.assertGreater(np.linalg.norm(q, axis=1).max(), 9.99)
                self.assertLess(np.abs(np.linalg.norm(q, axis=1) - 10.0).max(), 0.35)
        self.assertEqual(len(few[1]) - int((~inside).sum()), 600)
        whole = region.reduce_region(p, f, inside, side, tolerance=0.02)
        self.assertLess(abs(len(fine[1]) - len(whole[1])), 0.15 * len(whole[1]))
        self.assertTrue(0.0 <= min(seen) and max(seen) <= 1.0 and len(seen) > 5)

    def test_reduce_within_a_measured_distance(self):
        p, f = ball(5)
        inside = p[f].mean(axis=1)[:, 2] > 0
        q, g, _tags = region.reduce_within(p, f, inside, tolerance=0.02)
        made = q[g[int((~inside).sum()):]]
        # flat faces between points on (or by) the ball: their middles lie inside it, at most the
        # tolerance (and the 0.0024 mm the ball's own faces lie inside)
        middles = np.linalg.norm(made.mean(axis=1), axis=1)
        self.assertGreater(middles.min(), 10.0 - 0.02 - 0.004)
        self.assertLess(np.linalg.norm(made.reshape(-1, 3), axis=1).max(), 10.02)
        self.assertLess(len(made), 0.75 * inside.sum())

    def test_open_body_keeps_its_open_edge_straight(self):
        # the top gone: the wall's open edge may lose its middle corners, not its place
        keep = ~self.top
        q, g, tags = region.reduce_region(
            self.p, self.f[keep], self.side[keep] == 1, self.side[keep], tolerance=0.01)
        wall = q[g[tags == 1]]
        self.assertIn(int((tags == 1).sum()), (40 - 9 - 2, 40 - 8 - 2, 40 - 7 - 2))
        self.assertAlmostEqual(0.5 * np.linalg.norm(np.cross(
            wall[:, 1] - wall[:, 0], wall[:, 2] - wall[:, 0]), axis=1).sum(), 100.0, places=6)

    def test_cancel(self):
        class Stop(Exception):
            pass

        def stop(_done):
            raise Stop()

        with self.assertRaises(Stop):
            region.reduce_region(self.p, self.f, self.top, self.side, target=50, progress=stop)


class RemeshTest(RegionCase):
    def test_even_faces_on_a_flat_top(self):
        p, f, side = grid_box()
        top = side == 5
        q, g, tags = region.remesh_region(p, f, top, side, edge=0.5, uniform=True)
        # triangles of 0.5 mm sides on 100 mm2: 100 / (0.433 x 0.25) = 924
        made = int((tags == 5).sum())
        self.assertTrue(800 < made < 1100, made)
        self.assertClosed(q, g)
        self.assertAlmostEqual(volume(q, g), 1000.0, places=6)
        # outside, the 40 faces on the rim are cut in two (their 1 mm edges into 0.5 mm), no other
        self.assertEqual(int((tags != 5).sum()), 1000 + 40)
        self.assertAlmostEqual(float(q[g[tags == 5]][:, :, 2].min()), 10.0, places=9)

    def test_a_side_of_two_triangles(self):
        # a plain cube: the side's four 10 mm edges are its rim (it came out as 20,000 faces of
        # no area); 100 mm2 of 1 mm triangles: 100 / 0.433 = 231
        p, f, side = grid_box(n=1)
        for uniform in (True, False):
            q, g, tags = region.remesh_region(p, f, side == 5, side, edge=1.0, uniform=uniform)
            self.assertClosed(q, g)
            self.assertAlmostEqual(volume(q, g), 1000.0, places=6)
            corners = q[g]
            area = 0.5 * np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0],
                                                 corners[:, 2] - corners[:, 0]), axis=1)
            self.assertGreater(area.min(), 1e-3)
            made = int((tags == 5).sum())
            self.assertTrue(200 < made < 280 if uniform else 2 <= made < 280, made)

    def test_a_ball_keeps_its_volume(self):
        p, f = ball(5)
        inside = p[f].mean(axis=1)[:, 2] > 0
        for uniform in (True, False):
            q, g, _tags = region.remesh_region(p, f, inside, edge=1.5, uniform=uniform)
            self.assertClosed(q, g)
            self.assertAlmostEqual(volume(q, g) / volume(p, f), 1.0, places=4)
            far = np.linalg.norm(q, axis=1)
            self.assertGreater(far.min(), 9.9)
            self.assertLess(far.max(), 10.15)

    def test_preserve_sharp_edges(self):
        # a cube of one face group: with sharp edges preserved its 12 edges and 8 corners stay
        p, f, side = grid_box(n=4)
        inside = side != 4  # (all but the bottom)
        q, g, _tags = region.remesh_region(p, f, inside, None, edge=1.0, uniform=True, sharp=True)
        self.assertClosed(q, g)
        self.assertAlmostEqual(volume(q, g), 1000.0, places=4)
        on = (np.isclose(q, 0.0, atol=1e-6) | np.isclose(q, 10.0, atol=1e-6)).any(axis=1)
        self.assertTrue(on.all())


if __name__ == "__main__":
    unittest.main()
