# SPDX-License-Identifier: LGPL-2.1-or-later
"""simulation_results_core.ray_hit with its triangles' corners and edges worked out once
(ray_parts; efficiency sweep S12-09: the probes' hover cast a ray 25 times a second and
gathered them anew each time). The same hit as before for every ray. Plain Python and
numpy, no FreeCAD."""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

try:
    import numpy  # noqa: F401

    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False

from fission180 import simulation_results_core as core  # noqa: E402


def old_ray_hit(origin, direction, vertices, triangles):
    """ray_hit as it was before ray_parts."""
    import numpy as np

    vertices = np.asarray(vertices, dtype=float)
    triangles = np.asarray(triangles, dtype=np.int64)
    if len(triangles) == 0:
        return None
    o = np.asarray(origin, dtype=float)
    dvec = np.asarray(direction, dtype=float)
    v0 = vertices[triangles[:, 0]]
    e1 = vertices[triangles[:, 1]] - v0
    e2 = vertices[triangles[:, 2]] - v0
    p = np.cross(dvec, e2)
    det = np.einsum("ij,ij->i", e1, p)
    ok = np.abs(det) > 1e-14
    inv = np.zeros_like(det)
    inv[ok] = 1.0 / det[ok]
    s = o - v0
    u = np.einsum("ij,ij->i", s, p) * inv
    q = np.cross(s, e1)
    v = (q @ dvec) * inv
    t = np.einsum("ij,ij->i", e2, q) * inv
    eps = 1e-9
    hit = ok & (u >= -eps) & (v >= -eps) & (u + v <= 1.0 + eps) & (t > 0)
    if not hit.any():
        return None
    distance = np.where(hit, t, np.inf)
    i = int(np.argmin(distance))
    return float(t[i]), i, (float(1.0 - u[i] - v[i]), float(u[i]), float(v[i]))


@unittest.skipUnless(HAVE_NUMPY, "numpy not installed")
class RayParts(unittest.TestCase):
    def test_same_hit_with_kept_parts(self):
        import numpy as np

        rnd = random.Random(12)
        rng = np.random.default_rng(12)
        vertices = rng.uniform(-10, 10, size=(400, 3))
        triangles = rng.integers(0, 400, size=(700, 3))
        parts = core.ray_parts(vertices, triangles)
        hits = 0
        for _ in range(300):
            origin = (rnd.uniform(-15, 15), rnd.uniform(-15, 15), rnd.uniform(-15, 15))
            target = vertices[rnd.randrange(400)]
            direction = tuple(float(target[k] - origin[k]) for k in range(3))
            want = old_ray_hit(origin, direction, vertices, triangles)
            self.assertEqual(core.ray_hit(origin, direction, vertices, triangles), want)
            self.assertEqual(core.ray_hit(origin, direction, None, None, parts), want)
            hits += want is not None
        self.assertGreater(hits, 100)

    def test_no_triangles(self):
        self.assertIsNone(core.ray_parts([(0, 0, 0)], []))
        self.assertIsNone(core.ray_hit((0, 0, 1), (0, 0, -1), [(0, 0, 0)], []))


if __name__ == "__main__":
    unittest.main()
