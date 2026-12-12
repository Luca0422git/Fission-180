# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's skyboxes, the pure part (fission180/vr_skybox_core.py). Luca (2026-12-12): something to
look at in the void, "a vaporwave skybox, a matrix one with falling text, a gradient, maybe a
geometric city. Nothing crazy. Nothing that's going to take away from GPU and CPU resources",
and then "make all of them". Each is a big inside-out shape around your head: a few hundred
triangles, textures painted once, the matrix moved by its texture. Runs without FreeCAD."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import theme  # noqa: E402
from fission180 import vr_look  # noqa: E402
from fission180 import vr_math as m  # noqa: E402
from fission180 import vr_settings_core  # noqa: E402
from fission180 import vr_skybox_core as core  # noqa: E402

NEON = dict(theme.DARK, primary="#ff2bd6", secondary="#00f0ff", alert="#ff3b3b", outline="#ffe600",
            background="#07030f", primary_dim="#7a1872", grid_major="#5a1f63")
LOOKS = (("dark", theme.DARK), ("light", theme.LIGHT), ("neon", NEON))
HEX = r"^#[0-9a-f]{6}$"


def _triangle_normal(points, tri):
    a, b, c = (points[i] for i in tri)
    return m.cross(m.sub(b, a), m.sub(c, a))


class Kinds(unittest.TestCase):
    def test_every_skybox_the_settings_offer(self):
        offered = [k for k, _label in vr_settings_core.SKYBOXES if k != "off"]
        self.assertEqual(list(core.KINDS), offered)

    def test_well_inside_the_eye_cameras_far_plane(self):
        self.assertGreater(core.RADIUS, 20.0)
        self.assertLess(core.RADIUS, 1000.0 * 0.5)  # Fission180XR: far plane 1000 m


class Dome(unittest.TestCase):
    def test_a_sphere_around_the_head(self):
        points, tris, elevations = core.dome(10.0, around=12, rings=8)
        self.assertEqual(len(points), len(elevations))
        for p in points:
            self.assertAlmostEqual(m.length(p), 10.0, places=6)
        self.assertAlmostEqual(min(elevations), -90.0)
        self.assertAlmostEqual(max(elevations), 90.0)
        for tri in tris:
            self.assertEqual(len(tri), 3)
            self.assertTrue(all(0 <= i < len(points) for i in tri))

    def test_inside_out_its_faces_look_at_the_head(self):
        points, tris, _e = core.dome(10.0, around=12, rings=8)
        for tri in tris:
            middle = m.mul(m.add(m.add(points[tri[0]], points[tri[1]]), points[tri[2]]), 1.0 / 3.0)
            self.assertLess(m.dot(_triangle_normal(points, tri), middle), 0.0, tri)

    def test_closed(self):
        points, tris, _e = core.dome(10.0, around=12, rings=8)
        edges = {}
        for tri in tris:
            for i in range(3):
                a, b = tri[i], tri[(i + 1) % 3]
                edges[(min(a, b), max(a, b))] = edges.get((min(a, b), max(a, b)), 0) + 1
        self.assertTrue(all(n == 2 for n in edges.values()), "every edge shared by two triangles: no holes")


class Colours(unittest.TestCase):
    def test_ramp(self):
        stops = [(-90.0, "#000000"), (0.0, "#ff0000"), (90.0, "#0000ff")]
        self.assertEqual(core.ramp(stops, 0.0), (1.0, 0.0, 0.0))
        self.assertEqual(core.ramp(stops, -90.0), (0.0, 0.0, 0.0))
        self.assertEqual(core.ramp(stops, 120.0), (0.0, 0.0, 1.0))  # clamped
        r, g, b = core.ramp(stops, 45.0)
        self.assertAlmostEqual(r, 0.5, places=2)
        self.assertAlmostEqual(b, 0.5, places=2)

    def test_mix(self):
        self.assertEqual(core.mix("#000000", "#ffffff", 0.0), "#000000")
        self.assertEqual(core.mix("#000000", "#ffffff", 1.0), "#ffffff")
        self.assertEqual(core.mix("#000000", "#ffffff", 0.5), "#808080")

    def test_every_skybox_in_every_look(self):
        for name, palette in LOOKS:
            roles = vr_look.roles(name, palette)
            for kind in core.KINDS:
                colours = core.palette(kind, name, roles)
                stops = colours["stops"]
                self.assertGreaterEqual(len(stops), 3, (kind, name))
                self.assertEqual([e for e, _c in stops], sorted(e for e, _c in stops), (kind, name))
                for _e, colour in stops:
                    self.assertRegex(colour, HEX, (kind, name))
                for key, value in colours.items():
                    if key != "stops":
                        self.assertRegex(value, HEX, (kind, name, key))

    def test_the_gradient_and_the_city_follow_the_look(self):
        for kind in ("gradient", "city"):
            seen = {name: core.palette(kind, name, vr_look.roles(name, palette))["stops"] for name, palette in LOOKS}
            self.assertNotEqual(seen["dark"], seen["light"], kind)
            self.assertNotEqual(seen["dark"], seen["neon"], kind)
        light = core.palette("gradient", "light", vr_look.roles("light", theme.LIGHT))
        dark = core.palette("gradient", "dark", vr_look.roles("dark", theme.DARK))
        top = lambda p: vr_look.luminance(p["stops"][-1][1])  # noqa: E731
        self.assertGreater(top(light), top(dark), "a light sky for the Light look")

    def test_dark_skies_stay_dark_overhead(self):
        for kind in ("vaporwave", "matrix"):
            for name, palette in LOOKS:
                stops = core.palette(kind, name, vr_look.roles(name, palette))["stops"]
                self.assertLess(vr_look.luminance(stops[-1][1]), 0.05, (kind, name))


class Vaporwave(unittest.TestCase):
    def test_the_sun_ahead_above_the_horizon(self):
        quads, shade = core.sun_bands(50.0)
        self.assertGreater(len(quads), 8)
        for quad in quads:
            self.assertEqual(len(quad), 4)
            for p in quad:
                self.assertLess(p[2], 0.0)  # ahead (-Z)
                self.assertLess(m.length(p), 50.0)  # in front of the dome
        self.assertEqual(len(shade), len(quads))
        for top, bottom in shade:
            self.assertTrue(0.0 <= top <= bottom <= 1.0)
        lowest = min(p[1] for q in quads for p in q)
        self.assertGreater(lowest, 0.0, "above the horizon")

    def test_the_suns_lower_half_is_striped(self):
        quads, shade = core.sun_bands(50.0)
        lower = sorted((s[0], s[1]) for s in shade if s[0] >= 0.5)
        gaps = [b[0] - a[1] for a, b in zip(lower, lower[1:])]
        self.assertTrue(any(g > 0.01 for g in gaps), "gaps between the lower stripes")
        upper = sorted((s[0], s[1]) for s in shade if s[1] <= 0.5 + 1e-9)
        self.assertGreaterEqual(len(upper), 12, "a round top")
        self.assertTrue(all(abs(b[0] - a[1]) < 1e-9 for a, b in zip(upper, upper[1:])), "the top half solid")

    def test_the_glowing_floor_grid(self):
        lines = core.floor_grid(50.0)
        self.assertGreater(len(lines), 20)
        for a, b, fade_a, fade_b in lines:
            self.assertAlmostEqual(a[1], -core.GRID_DEPTH)
            self.assertAlmostEqual(b[1], -core.GRID_DEPTH)
            self.assertLess(m.length(a), 50.0)
            self.assertLess(m.length(b), 50.0)
            self.assertTrue(0.0 <= fade_a <= 1.0 and 0.0 <= fade_b <= 1.0)


class Matrix(unittest.TestCase):
    def test_strips_around_the_head(self):
        strips = core.strips(30.0, -20.0, 20.0, 32)
        self.assertEqual(len(strips), 32)
        for i, (points, uv) in enumerate(strips):
            self.assertEqual(len(points), 4)
            for p in points:
                self.assertAlmostEqual(math.hypot(p[0], p[2]), 30.0, places=6)
            nxt = strips[(i + 1) % 32]
            self.assertAlmostEqual(points[1][0], nxt[0][0][0], places=6)  # no gaps between strips
            self.assertAlmostEqual(points[1][2], nxt[0][0][2], places=6)
            self.assertGreater(uv[1][0], uv[0][0])
        # whole glyph columns per strip: a strip falling at its own speed never cuts a column
        width = strips[0][1][1][0] - strips[0][1][0][0]
        self.assertAlmostEqual(width * core.MATRIX_COLUMNS, round(width * core.MATRIX_COLUMNS), places=6)

    def test_glyphs(self):
        columns = core.matrix_glyphs(7, 16, 24)
        self.assertEqual(columns, core.matrix_glyphs(7, 16, 24), "made the same each time")
        self.assertEqual(len(columns), 16)
        for column in columns:
            self.assertEqual(len(column), 24)
            lit = [b for _ch, b in column if b > 0.0]
            self.assertTrue(lit, "something falls in every column")
            self.assertEqual(max(lit), 1.0, "each drop has a bright head")
            for ch, brightness in column:
                self.assertTrue(0.0 <= brightness <= 1.0)
                if brightness > 0.0:
                    self.assertIn(ch, core.GLYPHS)

    def test_falls_slowly_by_moving_its_texture(self):
        for speed in core.MATRIX_SPEEDS:
            self.assertGreater(speed, 0.0)
            self.assertLess(speed, 0.2, "slowly: under a fifth of the texture a second")
        self.assertEqual(core.scroll(0.0, 0.05), 0.0)
        self.assertAlmostEqual(core.scroll(10.0, 0.05), 0.5)
        self.assertAlmostEqual(core.scroll(30.0, 0.05), 0.5)  # wraps
        self.assertTrue(0.0 <= core.scroll(12345.678, 0.07) < 1.0)


class City(unittest.TestCase):
    def test_buildings_all_round_the_horizon(self):
        near = core.buildings(3, 40, 60.0)
        self.assertEqual(near, core.buildings(3, 40, 60.0), "made the same each time")
        self.assertEqual(len(near), 40)
        angles = sorted(b["angle"] for b in near)
        self.assertLess(max(b2 - b1 for b1, b2 in zip(angles, angles[1:])), math.radians(25.0), "no big holes")
        for b in near:
            self.assertGreater(b["height"], 0.0)
            self.assertGreater(b["width"], 0.0)

    def test_silhouettes_rise_from_below_the_horizon(self):
        quads = core.building_quads(core.buildings(3, 40, 60.0), 60.0)
        self.assertGreaterEqual(len(quads), 40)
        standing = 0
        for points, size in quads:
            self.assertEqual(len(points), 4)
            low = min(p[1] for p in points)
            high = max(p[1] for p in points)
            standing += abs(low + core.GROUND_DEPTH) < 1e-9  # (else a narrower top on a building)
            self.assertGreater(high, 0.0)
            for p in points:
                self.assertLess(m.length(p), core.RADIUS)
            self.assertEqual(len(size), 2)
        self.assertEqual(standing, 40, "every building stands on the ground, below the horizon")


class Cheap(unittest.TestCase):
    def test_a_few_hundred_triangles_each(self):
        for kind in core.KINDS:
            count = core.triangles(kind)
            self.assertGreater(count, 50, kind)
            self.assertLessEqual(count, 800, kind)


class FollowsTheHead(unittest.TestCase):
    def test_its_position_not_its_turn(self):
        head = ((0.3, 1.7, -0.2), m.axis_angle((0.0, 1.0, 0.0), 1.0))
        self.assertEqual(core.place(head), (0.3, 1.7, -0.2))
        self.assertIsNone(core.place(None))


if __name__ == "__main__":
    unittest.main()
