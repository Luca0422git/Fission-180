# SPDX-License-Identifier: LGPL-2.1-or-later
"""mesh.analyze counts a mesh's open and non-manifold edges in one pass
(mesh_core.open_and_non_manifold_edges) instead of three: the answers must be the same as
boundary_edges, non_manifold_edges and boundary_loops give, in the same order (efficiency
sweep S08-05). Runs without FreeCAD."""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import mesh_core as mc  # noqa: E402


def sphere(n=12):
    """A closed UV sphere's facets (point indices), facing out."""
    m = 2 * n
    facets = []
    top, bottom = 0, 1 + (n - 1) * m

    def ring(i, j):
        return 1 + (i - 1) * m + (j % m)

    for j in range(m):
        facets.append((top, ring(1, j), ring(1, j + 1)))
        facets.append((bottom, ring(n - 1, j + 1), ring(n - 1, j)))
    for i in range(1, n - 1):
        for j in range(m):
            a, b = ring(i, j), ring(i, j + 1)
            c, d = ring(i + 1, j + 1), ring(i + 1, j)
            facets += [(a, d, c), (a, c, b)]
    return facets


def broken(facets, holes, seed):
    """Facets taken out (holes), a few doubled, a fin on one edge (non-manifold) and a
    facet turned over."""
    rng = random.Random(seed)
    gone = set(rng.sample(range(len(facets)), holes))
    out = [f for i, f in enumerate(facets) if i not in gone]
    out += out[:5]
    a, b, _c = out[10]
    out.append((a, b, 10**6))
    a, b, c = out[20]
    out[20] = (a, c, b)
    return out


def bow_tie():
    """Two triangles that touch at one point: two holes that share it."""
    return [(0, 1, 2), (0, 3, 4)]


class OnePass(unittest.TestCase):
    def check(self, facets):
        open_edges, non_manifold = mc.open_and_non_manifold_edges(facets)
        self.assertEqual(open_edges, mc.boundary_edges(facets))
        self.assertEqual(non_manifold, mc.non_manifold_edges(facets))
        self.assertEqual(mc.boundary_loops(facets, open_edges), mc.boundary_loops(facets))
        self.assertEqual(open_edges, mc.boundary_edges(facets))  # not changed by the loops

    def test_closed_sphere(self):
        facets = sphere()
        self.check(facets)
        self.assertEqual(mc.open_and_non_manifold_edges(facets), ([], []))

    def test_broken_spheres(self):
        for seed in range(6):
            facets = broken(sphere(14), 3 + 4 * seed, seed)
            self.check(facets)
            open_edges, non_manifold = mc.open_and_non_manifold_edges(facets)
            self.assertTrue(open_edges)
            self.assertTrue(non_manifold)

    def test_bow_tie_and_empty(self):
        self.check(bow_tie())
        self.assertEqual(len(mc.boundary_loops(bow_tie(), mc.boundary_edges(bow_tie()))), 2)
        self.check([])

    def test_shuffled_facets(self):
        facets = broken(sphere(10), 9, 42)
        rng = random.Random(7)
        for _ in range(4):
            rng.shuffle(facets)
            self.check(list(facets))


if __name__ == "__main__":
    unittest.main()
