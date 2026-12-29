# SPDX-License-Identifier: LGPL-2.1-or-later
"""form_wrap and form_analysis against shapes whose sums are known: a ring, a ball, a noisy scan, a slab, a ball in a
ball. Runs without FreeCAD."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import form_analysis as an  # noqa: E402
from fission180 import form_cage as fc  # noqa: E402
from fission180 import form_check, form_create, form_script, form_subdiv as fs, form_tools as ft  # noqa: E402
from fission180 import form_wrap as fw  # noqa: E402

NONE = fc.Cage([], [])


def sides(quads):
    quads = np.asarray(quads)
    return np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])


def ring(big=30.0, small=10.0, n=90, m=40):
    a, b = np.meshgrid(np.arange(n) * 2 * np.pi / n, np.arange(m) * 2 * np.pi / m, indexing="ij")
    out = big + small * np.cos(b)
    points = np.stack([out * np.cos(a), out * np.sin(a), small * np.sin(b)], -1).reshape(-1, 3)
    i = np.arange(n * m).reshape(n, m)
    j = np.roll(i, -1, 0)
    return points, sides(np.stack([i, j, np.roll(j, -1, 1), np.roll(i, -1, 1)], -1).reshape(-1, 4))


def ball(radius=20.0, n=14):
    cage = fc.box(2, 2, 2, (n, n, n))
    places = np.tan(cage.points * np.pi / 4)
    return places * radius / np.linalg.norm(places, axis=1)[:, None], sides(cage.faces)


def off_ring(points, big=30.0, small=10.0):
    return abs(np.hypot(np.hypot(points[:, 0], points[:, 1]) - big, points[:, 2]) - small)


class Wrap(unittest.TestCase):
    def test_a_ring_keeps_its_hole_and_the_distance_is_true(self):
        cage, far = fw.wrap(*ring(), fw.FACES, 200)
        self.assertEqual(cage.problems(), [])
        self.assertEqual(form_check.note(cage), "")
        self.assertTrue(cage.is_closed() and len(cage.bodies()) == 1)
        self.assertEqual(len(cage.points) - len(cage.edges()) + len(cage.faces), 0)  # (Euler: one hole)
        self.assertTrue(120 <= len(cage.faces) <= 300, len(cage.faces))
        # measured against the ring's own formula, not the mesh
        off = off_ring(fs.Refined(cage, 3).points)
        self.assertAlmostEqual(off.max(), far.largest, delta=0.1)
        self.assertLess(off.mean(), 0.15)
        self.assertAlmostEqual(fs.Refined(cage, 3).volume(), 2 * np.pi**2 * 30 * 100, delta=0.02 * 2 * np.pi**2 * 3000)

    def test_a_ball_from_each_start(self):
        points, triangles = ball()
        for start in fw.STARTS:
            cage, far = fw.wrap(points, triangles, start, 150)
            off = abs(np.linalg.norm(fs.Refined(cage, 3).points, axis=1) - 20)
            self.assertLess(off.max(), 0.25, start)
            self.assertLess(far.largest, 0.25, start)
            self.assertEqual(cage.problems(), [])

    def test_finer_where_it_is_far(self):
        points, triangles = ring()
        rough = fw.wrap(points, triangles, fw.FACES, 100)
        fine = fw.wrap(points, triangles, fw.FACES, 100, 0.15)
        self.assertGreater(rough[1].largest, 0.15)
        self.assertLessEqual(fine[1].largest, 0.15)
        self.assertGreater(len(fine[0].faces), len(rough[0].faces))
        self.assertLess(off_ring(fs.Refined(fine[0], 2).points).max(), 0.3)

    def test_a_ball_over_a_ring_says_the_hole(self):
        _cage, far = fw.wrap(*ring(), fw.BALL, 200)
        self.assertGreater(far.largest, 10)  # (the clay spans the hole of 40 mm)

    def test_noise_is_evened_out(self):
        points, triangles = ball(n=24)
        random = np.random.default_rng(5)
        rough = points * (1 + 0.01 * random.standard_normal(len(points)))[:, None]
        cage, _far = fw.wrap(rough, triangles, fw.FACES, 120)
        off = abs(np.linalg.norm(fs.Refined(cage, 3).points, axis=1) - 20)
        self.assertLess(off.mean(), 0.5 * abs(np.linalg.norm(rough, axis=1) - 20).mean())

    def test_a_scan_with_a_gap_in_it(self):
        points, triangles = ball()
        middle = points[triangles].mean(1)
        open_ = triangles[middle @ np.array([0.6, 0, 0.8]) < 19.0]
        self.assertLess(len(open_), len(triangles))
        cage, _far = fw.wrap(points, open_, fw.FACES, 150)
        self.assertTrue(cage.is_closed())
        self.assertAlmostEqual(fs.Refined(cage, 3).volume(), 4 / 3 * np.pi * 8000, delta=0.03 * 33510)

    def test_two_cubes_that_touch_at_an_edge(self):
        for spots in (((1, 1, 1), (2, 2, 1)), ((1, 1, 1), (2, 2, 2)), ((1, 2, 1), (2, 1, 2)), ((1, 1, 2), (2, 2, 1))):
            full = np.zeros((4, 4, 4), dtype=bool)
            for spot in spots:
                full[spot] = True
            self.assertEqual(fw._outside_of(fw._joined_well(full), np.zeros(3), 1.0).problems(), [], spots)
            turned = np.zeros((4, 4, 4), dtype=bool)
            turned[1:3, 1:3, 1:3] = True
            for spot in spots:
                turned[spot] = False
            self.assertEqual(fw._outside_of(fw._joined_well(turned), np.zeros(3), 1.0).problems(), [], spots)

    def test_stopped_and_refused(self):
        class Stop(Exception):
            pass

        def tick(_share):
            raise Stop()

        with self.assertRaises(Stop):
            fw.wrap(*ball(), fw.BOX, 50, tick=tick)
        with self.assertRaises(fc.FormError):
            fw.wrap([[0, 0, 0]], [], fw.BOX)
        flat = fc.sheet(40, 40, (6, 6))
        with self.assertRaises(fc.FormError) as said:
            fw.wrap(flat.points, sides(flat.faces), fw.FACES, 60)
        self.assertIn("open or very thin", str(said.exception))


class Analysis(unittest.TestCase):
    def made(self, *edits):
        return form_script.run(NONE, list(edits))[0]

    def test_the_wall_of_a_slab_and_of_a_hollow_ball(self):
        slab = self.made({"do": "plane", "length": 60, "width": 40, "length_faces": 4, "width_faces": 3},
                         {"do": "thicken", "thickness": 2.5})  # fmt: skip
        self.assertAlmostEqual(an.look(slab)["thinnest"][0], 2.5, places=6)
        outer = form_create.quadball(40, 6)
        inner = outer.copy(outer.points * 0.9 + [0.5, 0, 0])
        inner.faces = [f[::-1] for f in inner.faces]
        thin, place = an.look(ft.join(outer, inner))["thinnest"]
        self.assertAlmostEqual(thin, 1.5, delta=0.02)  # (20 - 18 - 0.5, on the side it was moved to)
        self.assertGreater(place[0], 17)

    def test_every_triangle_in_the_way_is_met_and_few_are_looked_at(self):
        """The numbers are those of holding every triangle against every way in, without doing so."""
        cage = fc.box(40, 30, 8, (6, 6, 2))
        random = np.random.default_rng(3)
        cage.points = [tuple(np.array(p) + random.normal(0, 0.4, 3)) for p in cage.points]
        surface = an.Surface(fs.Refined(cage, 2))
        got = an.thickness(surface)
        corner = np.concatenate([surface.quads[:, [0, 1, 2]], surface.quads[:, [0, 2, 3]]])
        a, b, c = (surface.points[corner[:, k]] for k in range(3))
        flat = np.cross(b - a, c - a)
        for place in range(0, len(got), 37):
            p, d = surface.points[place], -surface.normals[place]
            slope = flat @ d
            with np.errstate(all="ignore"):
                far = ((a - p) * flat).sum(1) / slope
            spot = p + far[:, None] * d
            met = (slope > 1e-12) & (far > 1e-6 * surface.size)
            for one, two in ((a, b), (b, c), (c, a)):
                met &= (np.cross(two - one, spot - one) * flat).sum(1) >= -1e-9 * slope
            self.assertAlmostEqual(got[place], far[met].min(), delta=1e-9)
        self.assertLess(an.LOOKED[0], 0.2 * len(got) * len(corner))

    def test_an_open_form_has_no_wall(self):
        sheet = fc.sheet(40, 40, (4, 4))
        self.assertIsNone(an.look(sheet)["thinnest"])
        numbers = an.values(an.THICKNESS, sheet, fs.Refined(sheet, 2))
        self.assertIn("open", an.words(an.THICKNESS, numbers, fs.Refined(sheet, 2).points, 1))

    def test_bends(self):
        ring_ = form_create.torus(60, 20, (24, 12))
        fine = fs.Refined(ring_, 2)
        bend = an.values(an.CURVATURE, ring_, fine)
        self.assertAlmostEqual(np.median(np.abs(bend)), 0.1, delta=0.005)  # (1 / 10 mm, everywhere)
        self.assertGreater(bend.min(), 0)
        turned = ring_.copy()
        turned.faces = [f[::-1] for f in turned.faces]
        self.assertLess(an.values(an.CURVATURE, turned, fs.Refined(turned, 2)).max(), 0)

    def test_large_forms_are_measured_too(self):
        cage = fc.box(100, 60, 4, (30, 20, 2))
        fine = fs.Refined(cage, 1)
        self.assertGreater(len(fine.points), an.MOST)
        far = an.values(an.THICKNESS, cage, fine)
        middle = np.abs(fine.points[:, :2] / [50, 30]).max(1) < 0.8
        np.testing.assert_allclose(far[middle], 4.0, atol=1e-6)

    def test_colours(self):
        rows = an.colours(an.THICKNESS, [0.5, 1.5, 2.0, 9.0, np.inf], 1.0)
        np.testing.assert_allclose(rows[0], an.RED)
        np.testing.assert_allclose(rows[1], an.GREEN)
        np.testing.assert_allclose(rows[2:], [an.GREY] * 3)
        rows = an.colours(an.CURVATURE, [2.0, -2.0, 0.0], 1.0)
        np.testing.assert_allclose(rows, [an.RED, an.BLUE, an.GREY])


if __name__ == "__main__":
    unittest.main()
