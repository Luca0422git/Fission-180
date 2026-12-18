# SPDX-License-Identifier: LGPL-2.1-or-later
"""Convert Mesh, Prismatic, fitting round areas without FreeCAD (fission180/mesh_fit_core.py,
known issue "Convert Mesh (Prismatic) merges flat faces only"): the fits, the regions a mesh
is cut into (a cylinder, a cone, a sphere, a torus each one region, a box's faces flat), the
same on a noisy, scan-like mesh, and the exact edges between fitted surfaces (circles where a
hole meets a face, lines where a fillet touches one)."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import numpy as np  # noqa: E402

from fission180 import mesh_convert_core as mc  # noqa: E402
from fission180 import mesh_fit_core as fc  # noqa: E402


# -- closed test meshes, facets facing out -----------------------------------------------------
def _revolved(profile, segments, closed_ends=True):
    """A closed mesh turned about Z from a profile [(rho, z)] that starts and ends on the
    axis (rho 0): rings of points, the ends single points."""
    pts = []
    rings = []
    for rho, z in profile:
        if rho == 0.0:
            rings.append([len(pts)])
            pts.append((0.0, 0.0, z))
            continue
        ring = []
        for k in range(segments):
            a = 2.0 * math.pi * k / segments
            ring.append(len(pts))
            pts.append((rho * math.cos(a), rho * math.sin(a), z))
        rings.append(ring)
    facets = []
    for lo, hi in zip(rings, rings[1:]):
        for k in range(segments):
            k2 = (k + 1) % segments
            if len(lo) == 1:
                facets.append((lo[0], hi[k2], hi[k]))
            elif len(hi) == 1:
                facets.append((lo[k], lo[k2], hi[0]))
            else:
                facets.append((lo[k], lo[k2], hi[k2]))
                facets.append((lo[k], hi[k2], hi[k]))
    return pts, _outward(pts, facets)


def _outward(pts, facets):
    """The facets wound so the mesh's volume is positive (facing out)."""
    from fission180 import mesh_core as core

    if core.signed_volume(pts, facets) < 0:
        facets = [(a, c, b) for a, b, c in facets]
    return facets


def cylinder_mesh(radius=5.0, height=12.0, segments=48, rings=6):
    prof = [(0.0, 0.0)] + [(radius, height * i / rings) for i in range(rings + 1)]
    return _revolved(prof + [(0.0, height)], segments)


def cone_mesh(r1=6.0, r2=2.0, height=8.0, segments=48, rings=6):
    prof = [(0.0, 0.0)]
    prof += [(r1 + (r2 - r1) * i / rings, height * i / rings) for i in range(rings + 1)]
    return _revolved(prof + [(0.0, height)], segments)


def sphere_mesh(radius=4.0, segments=48, rings=24):
    prof = [(0.0, -radius)]
    for i in range(1, rings):
        a = -math.pi / 2 + math.pi * i / rings
        prof.append((radius * math.cos(a), radius * math.sin(a)))
    return _revolved(prof + [(0.0, radius)], segments)


def torus_mesh(major=8.0, minor=2.0, segments=48, tube=24):
    pts = []
    for i in range(segments):
        u = 2 * math.pi * i / segments
        for j in range(tube):
            v = 2 * math.pi * j / tube
            rho = major + minor * math.cos(v)
            pts.append((rho * math.cos(u), rho * math.sin(u), minor * math.sin(v)))
    facets = []
    for i in range(segments):
        for j in range(tube):
            a = i * tube + j
            b = ((i + 1) % segments) * tube + j
            c = ((i + 1) % segments) * tube + (j + 1) % tube
            d = i * tube + (j + 1) % tube
            facets += [(a, b, c), (a, c, d)]
    return pts, _outward(pts, facets)


def box_mesh(x=20.0, y=10.0, z=5.0):
    pts = [(0, 0, 0), (x, 0, 0), (x, y, 0), (0, y, 0), (0, 0, z), (x, 0, z), (x, y, z), (0, y, z)]
    pts = [tuple(float(c) for c in p) for p in pts]
    facets = [
        (0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
        (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7),
    ]  # fmt: skip
    return pts, _outward(pts, facets)


def noisy(pts, sigma, seed=1):
    rng = np.random.default_rng(seed)
    return (np.asarray(pts) + rng.normal(0.0, sigma, (len(pts), 3))).tolist()


def kinds_of(models):
    out = {}
    for m in models:
        k = m["kind"] if m is not None else "facet"
        out[k] = out.get(k, 0) + 1
    return out


def biggest(region, models, kind):
    """The model of the region of `kind` with the most facets."""
    counts = {}
    for r in region.tolist():
        counts[r] = counts.get(r, 0) + 1
    found = [r for r, m in enumerate(models) if m is not None and m["kind"] == kind]
    return models[max(found, key=lambda r: counts.get(r, 0))]["model"] if found else None


class Fits(unittest.TestCase):
    """Each fit gives back the surface its points were made on."""

    def setUp(self):
        self.rng = np.random.default_rng(3)

    def test_cylinder_from_a_quarter(self):
        a = self.rng.uniform(0, math.pi / 2, 200)
        z = self.rng.uniform(0, 10, 200)
        axis = fc._unit([0.2, -0.1, 1.0])
        e1, e2 = fc._basis(axis)
        c = np.array([3.0, 4.0, 5.0])
        X = c + 7.0 * (np.cos(a)[:, None] * e1 + np.sin(a)[:, None] * e2) + z[:, None] * axis
        N = np.cos(a)[:, None] * e1 + np.sin(a)[:, None] * e2
        m = fc.fit_cylinder(X, N)
        self.assertAlmostEqual(m.radius, 7.0, places=6)
        self.assertAlmostEqual(abs(float(m.axis @ axis)), 1.0, places=9)
        self.assertLess(np.abs(m.distance(X)).max(), 1e-6)

    def test_cone_sphere_torus(self):
        cone = fc.Cone([1.0, 2.0, 3.0], [0, 0, 1], math.radians(30))
        h = self.rng.uniform(2, 6, 300)
        a = self.rng.uniform(0, 1.2, 300)
        r = h * math.tan(math.radians(30))
        X = np.column_stack([1 + r * np.cos(a), 2 + r * np.sin(a), 3 + h])
        N = cone.normal(X)
        m = fc.fit_cone(X, N, X)
        self.assertAlmostEqual(math.degrees(m.angle), 30.0, places=5)
        self.assertLess(np.linalg.norm(m.apex - [1, 2, 3]), 1e-5)
        s = fc.Sphere([0, 1, 2], 3.0)
        d = self.rng.normal(size=(300, 3)) * [1, 1, 0.3] + [0, 0, 1]
        d = d / np.linalg.norm(d, axis=1)[:, None]
        X = s.center + 3.0 * d
        self.assertAlmostEqual(fc.fit_sphere(X).radius, 3.0, places=7)
        t = fc.Torus([0, 0, 0], [0, 0, 1], 7.5, 1.5)
        u = self.rng.uniform(0, 1.5, 300)
        v = self.rng.uniform(math.pi, 1.5 * math.pi, 300)
        X = np.column_stack(
            [(7.5 + 1.5 * np.cos(v)) * np.cos(u), (7.5 + 1.5 * np.cos(v)) * np.sin(u), 1.5 * np.sin(v)]
        )
        m = fc.fit_torus(X, t.normal(X), X)
        self.assertAlmostEqual(m.major, 7.5, places=5)
        self.assertAlmostEqual(m.minor, 1.5, places=5)


class Regions(unittest.TestCase):
    """A closed mesh cut into one region per true surface."""

    def check(self, mesh, want, kind, size, noise=0.0):
        pts, facets = mesh
        if noise:
            pts = noisy(pts, noise)
        region, models, tol, _m = fc.segment(pts, facets)
        self.assertEqual(kinds_of(models), want, "tolerance %.4g" % tol)
        model = biggest(region, models, kind)
        return model, tol

    def test_a_box_stays_flat(self):
        region, models, _tol, _m = fc.segment(*box_mesh())
        self.assertEqual(kinds_of(models), {"plane": 6})

    def test_a_cylinder_is_one_round_face(self):
        m, _tol = self.check(cylinder_mesh(), {"plane": 2, "cylinder": 1}, "cylinder", 5.0)
        self.assertAlmostEqual(m.radius, 5.0, places=6)

    def test_a_cone_is_one_round_face(self):
        m, _tol = self.check(cone_mesh(), {"plane": 2, "cone": 1}, "cone", 0)
        self.assertAlmostEqual(math.degrees(m.angle), math.degrees(math.atan(4.0 / 8.0)), 4)

    def test_a_sphere_is_one_round_face(self):
        m, _tol = self.check(sphere_mesh(), {"sphere": 1}, "sphere", 0)
        self.assertAlmostEqual(m.radius, 4.0, places=6)

    def test_a_torus_is_one_round_face(self):
        m, _tol = self.check(torus_mesh(), {"torus": 1}, "torus", 0)
        self.assertAlmostEqual(m.major, 8.0, places=5)
        self.assertAlmostEqual(m.minor, 2.0, places=5)

    def test_a_noisy_cylinder(self):
        """A scan-like mesh: small, even triangles with noise (a twentieth of a mm on a 5 mm
        radius): still one cylinder of the right radius."""
        mesh = cylinder_mesh(segments=120, rings=30)
        pts, facets = mesh
        pts = noisy(pts, 0.02)
        region, models, tol, _m = fc.segment(pts, facets)
        kinds = kinds_of(models)
        self.assertEqual(kinds.get("cylinder"), 1, kinds)
        m = biggest(region, models, "cylinder")
        self.assertLess(abs(m.radius - 5.0), 0.02)
        share = float(np.mean(region == [r for r, x in enumerate(models) if x is m or (
            x is not None and x["model"] is m)][0]))
        self.assertGreater(share, 0.6)
        self.assertGreater(tol, 0.02)  # the noise was measured

    def test_the_tolerance_follows_the_noise(self):
        pts, facets = cylinder_mesh(segments=120, rings=30)
        clean = fc.fit_tolerance(fc.Mesh(pts, facets))
        rough = fc.fit_tolerance(fc.Mesh(noisy(pts, 0.02), facets))
        self.assertLess(clean, 0.01)
        self.assertGreater(rough, 0.03)


class Edges(unittest.TestCase):
    """The edges between fitted surfaces are their exact meeting lines and circles."""

    def test_a_hole_meets_its_face_in_a_circle(self):
        plane = fc.Plane([0, 0, 5], [0, 0, 1])
        hole = fc.Cylinder([10, 10, 0], [0, 0, 1], 1.5)
        a = np.linspace(0, 2 * math.pi, 12, endpoint=False)
        X = np.column_stack([10 + 1.5 * np.cos(a), 10 + 1.5 * np.sin(a), np.full(12, 5.0)])
        curve = fc.special_curve(plane, hole, X, 1e-3)
        self.assertEqual(curve["kind"], "circle")
        self.assertAlmostEqual(curve["radius"], 1.5, places=9)
        self.assertAlmostEqual(curve["center"][2], 5.0, places=9)

    def test_a_fillet_touches_its_face_along_a_line(self):
        top = fc.Plane([0, 0, 6], [0, 0, 1])
        fillet = fc.Cylinder([0, 0, 2], [0, 1, 0], 4.0)  # touches z = 6 at x = 0
        X = np.column_stack([np.zeros(5), np.linspace(0, 40, 5), np.full(5, 6.0)])
        curve = fc.special_curve(top, fillet, X, 1e-3)
        self.assertEqual(curve["kind"], "line")
        self.assertLess(abs(curve["point"][0]), 1e-9)
        self.assertLess(abs(curve["point"][2] - 6.0), 1e-9)

    def test_coaxial_turned_faces_meet_in_circles(self):
        shaft = fc.Cylinder([0, 0, 0], [0, 0, 1], 10.0)
        chamfer = fc.Cone([0, 0, 28.0], [0, 0, -1], math.radians(45))  # r 10 at z 18
        X = np.column_stack([10 * np.cos(np.arange(6.0)), 10 * np.sin(np.arange(6.0)), np.full(6, 18.0)])
        curve = fc.special_curve(shaft, chamfer, X, 1e-3)
        self.assertEqual(curve["kind"], "circle")
        self.assertAlmostEqual(curve["radius"], 10.0, places=9)
        self.assertAlmostEqual(curve["center"][2], 18.0, places=9)

    def test_corners_settle_on_three_surfaces(self):
        models = [fc.Plane([0, 0, 0], [1, 0, 0]), fc.Plane([0, 0, 0], [0, 1, 0]),
                  fc.Sphere([0, 0, 0], 2.0)]  # fmt: skip
        x = fc.settle(models, [[0.1, -0.05, 2.1]])[0]
        self.assertLess(np.linalg.norm(x - [0, 0, 2.0]), 1e-9)

    def test_outline_of_a_cylinder(self):
        pts, facets = cylinder_mesh()
        region, models, tol, mesh = fc.segment(pts, facets)
        models = fc.tidy(mesh, region, models, tol)
        found = fc.outline(mesh, region, models, tol)
        self.assertEqual(found["stats"]["circles"], 2)
        self.assertEqual(len(found["chains"]), 2)
        for ch in found["chains"]:
            self.assertTrue(ch["closed"])
            self.assertAlmostEqual(ch["radius"], 5.0, places=6)
        # the cylinder's face has both circles, each plane one
        loops = sorted(len(f["loops"]) for f in found["faces"].values())
        self.assertEqual(loops, [1, 1, 2])

    def test_the_flat_conversion_is_untouched(self):
        """mesh_convert_core (the flat faces Prismatic built before) still gives a box six
        faces: the fitting is a separate step."""
        pts, facets = box_mesh()
        out, stats = mc.faces(pts, facets, True, 1e-4)
        self.assertEqual(stats["faces"], 6)


if __name__ == "__main__":
    unittest.main()
