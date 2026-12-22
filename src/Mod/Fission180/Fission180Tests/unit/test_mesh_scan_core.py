# SPDX-License-Identifier: LGPL-2.1-or-later
"""A noisy scan's surfaces (fission180/mesh_denoise_core.py, mesh_scan_core.py). Pure Python and
numpy; the parts are made here, so the true sizes are known."""

import math
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fission180 import mesh_ai_core, mesh_denoise_core, mesh_fit_core as fc  # noqa: E402
from fission180 import mesh_scan_core as sc  # noqa: E402
from Fission180Tests.unit.test_mesh_orient_core import grid_box  # noqa: E402

SIZE = (24.0, 16.0, 8.0)
NOISE = 0.05


def scan(rounded=0.0, seed=2):
    """A block of 0.5 mm triangles, its 12 edges rounded, with noise on it."""
    points, facets = grid_box(SIZE, 0.5)
    # (its six sides joined: one point where they meet)
    P, back = np.unique(np.round(points, 6), axis=0, return_inverse=True)
    facets = back.reshape(-1)[np.asarray(facets, int)]
    if rounded:  # (each point to the nearest one of the block smaller by r all round, r off it)
        low, high = np.full(3, rounded), np.array(SIZE) - rounded
        inner = np.clip(P, low, high)
        way = P - inner
        P = inner + rounded * way / np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None]
    return P, P + np.random.default_rng(seed).normal(0.0, NOISE, P.shape), facets


class Noise(unittest.TestCase):
    def test_the_noise_goes_and_the_edges_stay(self):
        true, points, facets = scan()
        clean = mesh_denoise_core.denoised(points, facets)
        inside = np.ones(len(true), bool)
        # (on the top, a millimetre in from its edges: how far off z 8)
        inside &= (true[:, 2] == 8.0) & (np.abs(true[:, 0] - 12) < 11) & (np.abs(true[:, 1] - 8) < 7)
        before = np.abs(points[inside, 2] - 8.0).mean()
        after = np.abs(clean[inside, 2] - 8.0).mean()
        self.assertGreater(before, 0.035)
        self.assertLess(after, 0.4 * before)
        # the points on the sharp edge between top and front stay on it (0.05 of noise)
        edge = (true[:, 2] == 8.0) & (true[:, 1] == 0.0) & (np.abs(true[:, 0] - 12) < 11)
        self.assertLess(np.abs(clean[edge][:, 1:] - [0.0, 8.0]).max(), 0.25)

    def test_what_a_scan_is(self):
        true, points, facets = scan()
        self.assertGreater(len(facets), mesh_ai_core.SCAN_FROM)
        self.assertFalse(mesh_ai_core.is_scan(len(facets), fc.roughness(true, facets)))
        rough = fc.roughness(points, facets)
        self.assertTrue(mesh_ai_core.is_scan(len(facets), rough))
        # cleaned first, it takes no longer than a CAD export; a coarse noisy mesh does
        self.assertEqual(
            mesh_ai_core.estimate_seconds(100000, "prismatic", rough),
            mesh_ai_core.estimate_seconds(100000, "prismatic", 0.0),
        )
        self.assertGreater(
            mesh_ai_core.estimate_seconds(4000, "prismatic", rough),
            mesh_ai_core.estimate_seconds(4000, "prismatic", 0.0),
        )


class Faces(unittest.TestCase):
    def sharp(self, rounded):
        _true, points, facets = scan(rounded)
        off = 0.02 * fc.roughness(points, facets) * 0.5
        clean = mesh_denoise_core.denoised(points, facets)
        region, models, tol, m = fc.segment(fc.Mesh(clean, facets, None, 0.2 * off), None, 1.4 * off)
        return sc.sharpened(m, region, models, tol)

    def test_a_block_with_rounded_edges_is_six_flat_faces(self):
        points, label, models, info = self.sharp(1.0)
        self.assertEqual([x["kind"] for x in models], ["plane"] * 6)
        # its corners are the sharp block's: 24 x 16 x 8
        self.assertLess(np.abs(np.ptp(points, axis=0) - SIZE).max(), 0.06)
        self.assertLess(abs(info["radius"] - 1.0), 0.45)
        # twelve edges: 4 (24 + 16 + 8) = 192 mm
        self.assertLess(abs(info["length"] - 192.0), 40.0)
        self.assertEqual(sorted(np.unique(label)), list(range(6)))

    def test_nothing_is_said_of_sharp_edges(self):
        _points, _label, models, info = self.sharp(0.0)
        self.assertEqual(len(models), 6)
        self.assertIsNone(info["radius"])


class Pieces(unittest.TestCase):
    def test_a_hole_with_flared_rims_is_a_cylinder(self):
        rng = np.random.default_rng(1)
        t = rng.uniform(0, 2 * math.pi, 400)
        z = rng.uniform(0, 5, 400)
        r = 1.0 + 0.4 * np.clip(0.4 - np.minimum(z, 5 - z), 0, 1) / 0.4 + rng.normal(0, 0.04, 400)
        X = np.column_stack([r * np.cos(t), r * np.sin(t), z])
        N = np.column_stack([-np.cos(t), -np.sin(t), 0 * t])
        model = sc.simplest(X, N, X, 0.075)
        self.assertEqual(model.kind, "cylinder")
        self.assertAlmostEqual(model.radius, 1.0, delta=0.02)

    def test_two_faces_touching_at_a_point_are_opened(self):
        # six triangles round the point 0; the labels 0 and 1 come in turns: 0 0 1 0 0 1
        rim = [(math.cos(k * math.pi / 3), math.sin(k * math.pi / 3), 0.0) for k in range(6)]
        points = [(0.0, 0.0, 0.0)] + rim
        facets = [(0, 1 + k, 1 + (k + 1) % 6) for k in range(6)]
        m = fc.Mesh(points, facets, np.arange(6))
        f, g, a, b = sc.sides(m.F)
        out = sc._unpinched(m, np.array([0, 0, 1, 0, 0, 1]), f, g, a, b)
        self.assertEqual(sorted(np.bincount(out).tolist()), [1, 5])


if __name__ == "__main__":
    unittest.main()
