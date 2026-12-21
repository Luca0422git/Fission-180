# SPDX-License-Identifier: LGPL-2.1-or-later
"""Convert Mesh, Organic, without FreeCAD (fission180/mesh_organic_core.py): a B-spline patch
fitted to a smooth height field within the tolerance, its control points making the same
surface (a plane is reproduced exactly), and a closed free-form mesh (an ellipsoid) cut into
smooth patches that cover it, with no cylinder or sphere taken for it."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402

from Fission180Tests.headless import work_clock  # noqa: E402
from fission180 import mesh_fit_core as fc  # noqa: E402
from fission180 import mesh_organic_core as oc  # noqa: E402
from test_mesh_fit_core import _revolved  # noqa: E402


def ellipsoid_mesh(a=10.0, b=7.0, c=5.0, segments=48, rings=24):
    pts, facets = _revolved(
        [(0.0, -1.0)]
        + [
            (math.cos(-math.pi / 2 + math.pi * i / rings), math.sin(-math.pi / 2 + math.pi * i / rings))
            for i in range(1, rings)
        ]
        + [(0.0, 1.0)],
        segments,
    )
    return [(x * a, y * b, z * c) for x, y, z in pts], facets


class Patches(unittest.TestCase):
    def test_a_bump_within_the_tolerance(self):
        rng = np.random.default_rng(0)
        xy = rng.uniform(0, 40, (4000, 2))
        z = 5 + 3 * np.exp(-((xy[:, 0] - 20) ** 2 + (xy[:, 1] - 22) ** 2) / 50.0)
        X = np.column_stack([xy, z])
        p = oc.fit_patch(X, [0, 0, 1], 0.01)
        self.assertIsNotNone(p)
        self.assertLess(np.abs(p.distance(X)).max(), 0.01)
        # its normal faces up and follows the slope
        n = p.normal(np.array([[20.0, 22.0, 8.0], [25.0, 22.0, 6.0]]))
        self.assertGreater(n[0, 2], 0.99)
        self.assertGreater(n[1, 0], 0.1)  # (downhill toward +x: the normal leans that way)

    def test_the_control_points_make_the_same_surface(self):
        """A uniform cubic B-spline reproduces straight lines: a sloped plane comes back exact,
        and each control point sits over its own place in the plane (the poles FreeCAD gets)."""
        rng = np.random.default_rng(1)
        xy = rng.uniform(-5, 5, (2000, 2))
        X = np.column_stack([xy, 0.2 * xy[:, 0] - 0.1 * xy[:, 1] + 3.0])
        p = oc.fit_patch(X, [0, 0, 1], 1e-6)
        self.assertLess(np.abs(p.distance(X)).max(), 1e-7)
        poles = p.poles().reshape(-1, 3)
        plane = 0.2 * poles[:, 0] - 0.1 * poles[:, 1] + 3.0
        self.assertLess(np.abs(poles[:, 2] - plane).max(), 1e-6)
        uk, vk = p.knots()
        su, sv = p.spans
        self.assertEqual(len(uk), su + 3 + 4)
        self.assertEqual(len(vk), sv + 3 + 4)

    def test_an_ellipsoid_becomes_smooth_patches(self):
        pts, facets = ellipsoid_mesh()
        began = work_clock.start()
        region, models, tol, mesh = fc.segment(pts, facets, organic=True)
        region, models = oc.patches(mesh, region, models, tol)
        patched = np.array([models[r] is not None and models[r]["kind"] == "bspline" for r in region])
        share = float(mesh.area[patched].sum() / mesh.area.sum())
        self.assertGreater(share, 0.9)
        for m in models:
            if m is not None and m["kind"] == "bspline":
                facets_of = np.nonzero(region == models.index(m))[0]
                X = mesh.P[np.unique(mesh.F[facets_of].ravel())]
                self.assertLess(np.abs(m["model"].distance(X)).max(), max(1.5 * tol, 1e-4 * mesh.diag) + 1e-9)
        self.assertLess(work_clock.since(began), 120)


if __name__ == "__main__":
    unittest.main()
