# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a pattern lands on a body and where Texture Map Controls' handles stand (pure
Python): the handles move, turn and size the pattern exactly the way they are dragged, a wood
grain has no seam where two faces meet, a free-form face has none inside it, and patterns are
drawn in their colours (appearance_textures.inks)."""

import importlib.util
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.join(HERE, "..", "..", "fission180")


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(PKG, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


textures = _load("appearance_textures")
mapping = _load("appearance_mapping")

MIDDLE = (20.0, 15.0, 5.0)  # a 40 x 30 x 10 box from the origin
EXTENT = (40.0, 30.0, 10.0)
SIZE = 10.0
TOP = ("plane", (0.0, 0.0, 1.0))


def add(a, b, k=1.0):
    return tuple(a[i] + b[i] * k for i in range(3))


def sub(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def turn_about(point, centre, axis, degrees):
    """`point` turned right-handed about the line through `centre` along `axis`."""
    k = mapping._unit(axis)
    p = sub(point, centre)
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    cross = mapping._cross(k, p)
    dot = mapping._dot(k, p)
    turned = tuple(p[i] * c + cross[i] * s + k[i] * dot * (1.0 - c) for i in range(3))
    return add(centre, turned)


def uv_at(point, options, face=TOP, solid=None, rotation=0.0):
    """The pattern's (u, v) at one point (a tiny triangle there: its first corner)."""
    tri = [point, add(point, (0.01, 0.0, 0.0)), add(point, (0.0, 0.01, 0.0))]
    return mapping.triangle_uvs(
        tri, options, SIZE, rotation, face, MIDDLE, 25.0, solid=solid
    )[0]


def frame(options, solid=None):
    return mapping.handle_frame(options, MIDDLE, EXTENT, SIZE, solid)


class Handles(unittest.TestCase):
    """A spot of the pattern goes exactly where the handle that moves it went."""

    CASES = [
        ({"projection": "automatic"}, TOP, None),
        ({"projection": "box"}, TOP, None),
        ({"projection": "planar", "axis": "z"}, TOP, None),
        ({"projection": "planar", "axis": "x"}, ("plane", (1.0, 0.0, 0.0)), None),
        ({"projection": "automatic"}, None, mapping.solid_axes(EXTENT)),
    ]
    SPOT = (27.0, 9.0, 10.0)  # a point on the top face

    def same(self, a, b, what):
        self.assertAlmostEqual(a[0], b[0], 6, what)
        self.assertAlmostEqual(a[1], b[1], 6, what)

    def test_the_offset_arrows_carry_the_pattern(self):
        for options, face, solid in self.CASES:
            before = uv_at(self.SPOT, options, face, solid)
            for key, direction in (("offset_u", "u"), ("offset_v", "v")):
                moved = dict(options, **{key: 7.0})
                way = frame(moved, solid)[direction]
                # the spot of the pattern that was at SPOT is now 7 mm along the arrow
                self.same(uv_at(add(self.SPOT, way, 7.0), moved, face, solid), before, (options, key))

    def test_the_arrows_stand_where_the_offset_put_the_pattern(self):
        for options, _face, solid in self.CASES:
            start = frame(options, solid)["anchor"]
            moved = frame(dict(options, offset_u=7.0, offset_v=-3.0), solid)
            want = add(add(start, moved["u"], 7.0), moved["v"], -3.0)
            for a, b in zip(moved["anchor"], want):
                self.assertAlmostEqual(a, b, 6, options)

    def test_the_ring_turns_the_pattern_the_way_it_is_dragged(self):
        for options, face, solid in self.CASES:
            options = dict(options, offset_u=4.0, offset_v=2.0)
            here = frame(options, solid)
            before = uv_at(self.SPOT, options, face, solid)
            turned = dict(options, rotation=25.0)
            spot = turn_about(self.SPOT, here["anchor"], here["turn"], 25.0)
            self.same(uv_at(spot, turned, face, solid), before, options)

    def test_the_look_rotation_turns_the_same_way(self):
        options, face, solid = self.CASES[0]
        here = frame(options, solid)
        before = uv_at(self.SPOT, options, face, solid)
        spot = turn_about(self.SPOT, here["anchor"], here["turn"], 40.0)
        self.same(uv_at(spot, options, face, solid, rotation=40.0), before, "look rotation")

    def test_scale_grows_the_pattern_about_the_handles(self):
        for options, face, solid in self.CASES:
            options = dict(options, offset_u=-5.0, rotation=30.0)
            anchor = frame(options, solid)["anchor"]
            before = uv_at(self.SPOT, options, face, solid)
            spot = add(anchor, sub(self.SPOT, anchor), 2.0)
            size = mapping.repeat_mm(SIZE / 1.0, 100.0, 200.0)
            tri = [spot, add(spot, (0.01, 0, 0)), add(spot, (0, 0.01, 0))]
            uv = mapping.triangle_uvs(
                tri, dict(options, scale=200.0), size, 0.0, face, MIDDLE, 25.0, solid=solid
            )[0]
            self.same(uv, before, options)

    def test_handles_stand_on_the_body(self):
        top = frame({"projection": "automatic"})
        self.assertAlmostEqual(top["anchor"][2], 10.0)  # on the top of the box
        side = frame({"projection": "planar", "axis": "x"})
        self.assertAlmostEqual(side["anchor"][0], 40.0)  # on the side Planar X looks out of
        self.assertGreater(top["radius"], 0.0)

    def test_cylindrical_offsets_go_round_and_along(self):
        options = {"projection": "cylindrical", "axis": "z"}
        here = frame(options)
        reach = 0.5 * math.sqrt(40.0**2 + 30.0**2 + 10.0**2)  # half the box's diagonal
        self.assertAlmostEqual(math.hypot(here["anchor"][0] - 20, here["anchor"][1] - 15), reach)
        moved = frame(dict(options, offset_v=6.0))
        self.assertAlmostEqual(moved["anchor"][2] - here["anchor"][2], 6.0)
        self.assertAlmostEqual(mapping._dot(moved["v"], (0, 0, 1)), 1.0)
        # the turn axis points into the body (the pattern turns as seen from outside)
        inward = sub(MIDDLE, here["anchor"])
        self.assertGreater(mapping._dot(here["turn"], inward), 0.0)


class Seams(unittest.TestCase):
    def test_a_wood_grain_meets_itself_across_an_edge(self):
        """The top face and the side face of a board share an edge: with the solid block,
        both faces have the same grain on it (the old per-face planes did not)."""
        solid = mapping.solid_axes(EXTENT)
        edge = [(40.0, 0.0, 10.0), (40.0, 30.0, 10.0)]
        top = mapping.triangle_uvs(
            [edge[0], edge[1], (0.0, 30.0, 10.0)], {}, SIZE, 0.0, TOP, MIDDLE, 25.0, solid=solid
        )
        side = mapping.triangle_uvs(
            [edge[0], (40.0, 0.0, 0.0), edge[1]],
            {},
            SIZE,
            0.0,
            ("plane", (1.0, 0.0, 0.0)),
            MIDDLE,
            25.0,
            solid=solid,
        )
        for a, b in ((top[0], side[0]), (top[1], side[2])):
            self.assertAlmostEqual(a[0], b[0], 9)
            self.assertAlmostEqual(a[1], b[1], 9)

    def test_the_grain_runs_along_the_board(self):
        grain, across = mapping.solid_axes((40.0, 30.0, 10.0))
        self.assertEqual(grain, (1.0, 0.0, 0.0))
        self.assertAlmostEqual(across[0], 0.0)
        self.assertGreater(across[1], across[2])
        self.assertGreater(across[2], 0.0)  # slanted: rings show on every side
        grain, _across = mapping.solid_axes((5.0, 5.0, 80.0))
        self.assertEqual(grain, (0.0, 0.0, 1.0))

    def test_rings_show_on_every_side_of_a_board(self):
        """No side of the board shows a single smeared ring: across it, v changes."""
        solid = mapping.solid_axes(EXTENT)
        sides = {
            "top": [(0, 0, 10), (0, 30, 10), (0, 0, 10)],
            "front": [(0, 0, 0), (0, 0, 10), (0, 0, 0)],
            "end": [(40, 0, 0), (40, 30, 0), (40, 0, 10)],
        }
        for name, (a, b, _c) in sides.items():
            tri = [a, b, (a[0] + 0.01, a[1], a[2])]
            uvs = mapping.triangle_uvs(tri, {}, SIZE, 0.0, None, MIDDLE, 25.0, solid=solid)
            self.assertGreater(abs(uvs[1][1] - uvs[0][1]), 0.4, name)

    def test_a_free_form_face_is_one_plane(self):
        """A curved strip of triangles (a free-form face): mapped on one plane, two
        triangles that share corners give them the same (u, v); each on its own plane (the
        old way) did not."""
        def z(x):
            return 0.02 * x * x

        xs = [0.0, 10.0, 20.0, 30.0]
        tris = []
        for i in range(3):
            a, b = (xs[i], 0.0, z(xs[i])), (xs[i + 1], 0.0, z(xs[i + 1]))
            c, d = (xs[i], 20.0, z(xs[i])), (xs[i + 1], 20.0, z(xs[i + 1]))
            tris += [(a, b, d), (a, d, c)]
        # (normals point down-ish with this winding: the plane takes the average either way)
        plane = mapping.face_projection(tris)
        self.assertIsNotNone(plane)
        seen = {}
        for tri in tris:
            for point, uv in zip(tri, mapping.triangle_uvs(list(tri), {}, SIZE, face=plane)):
                if point in seen:
                    self.assertAlmostEqual(seen[point][0], uv[0], 9)
                    self.assertAlmostEqual(seen[point][1], uv[1], 9)
                seen[point] = uv
        # each triangle on its own plane: the shared corner (10, 0, 2) lands apart
        first = mapping.triangle_uvs(list(tris[0]), {}, SIZE, face=("plane", mapping.triangle_normal(*tris[0])))
        second = mapping.triangle_uvs(list(tris[2]), {}, SIZE, face=("plane", mapping.triangle_normal(*tris[2])))
        self.assertGreater(abs(first[1][0] - second[0][0]) + abs(first[1][1] - second[0][1]), 1e-3)

    def test_a_closed_free_form_face_wraps_round_its_axis(self):
        """A lofted tube faces every way round: it is wrapped like a cylinder round the axis
        its normals turn round (no seam but the one a cylinder has), not cut up like Box."""
        tris = []
        steps = 24
        for i in range(steps):
            a0, a1 = 2 * math.pi * i / steps, 2 * math.pi * (i + 1) / steps
            r0, r1 = 10.0, 10.0
            p0 = (r0 * math.cos(a0), r0 * math.sin(a0), 0.0)
            p1 = (r0 * math.cos(a1), r0 * math.sin(a1), 0.0)
            q0 = (r1 * 0.8 * math.cos(a0), r1 * 0.8 * math.sin(a0), 30.0)
            q1 = (r1 * 0.8 * math.cos(a1), r1 * 0.8 * math.sin(a1), 30.0)
            tris += [(p0, p1, q1), (p0, q1, q0)]
        kind = mapping.face_projection(tris)
        self.assertEqual(kind[0], "cylinder")
        self.assertAlmostEqual(abs(kind[2][2]), 1.0, 3)  # round Z
        self.assertAlmostEqual(kind[1][0], 0.0, 6)
        self.assertGreater(kind[3], 7.0)
        self.assertLess(kind[3], 10.5)
        seen = {}
        for tri in tris:
            for point, uv in zip(tri, mapping.triangle_uvs(list(tri), {}, SIZE, face=kind)):
                key = tuple(round(c, 6) for c in point)
                if key in seen:  # the same spot of the pattern (whole repeats apart look alike)
                    for a, b in zip(seen[key], uv):
                        apart = abs(a - b) % 1.0
                        self.assertLess(min(apart, 1.0 - apart), 1e-6)
                seen[key] = uv


class Colours(unittest.TestCase):
    OAK = (0.72, 0.56, 0.36)

    def test_wood_grain_is_a_richer_colour_not_only_darker(self):
        """The old drawing only darkened the look's colour (r : g : b stayed as they were);
        the grain of a wood is a deeper, warmer brown of its own."""
        dark, _light = textures.inks("wood_oak", self.OAK)
        self.assertLess(sum(dark), sum(self.OAK))
        ratio_look = self.OAK[2] / self.OAK[0]
        ratio_grain = dark[2] / max(1e-6, dark[0])
        self.assertLess(ratio_grain, ratio_look - 0.05)

    def test_a_pattern_colour_is_used(self):
        dark, _light = textures.inks("wood_oak", self.OAK, (0.1, 0.2, 0.9))
        self.assertEqual(dark, (0.1, 0.2, 0.9))

    def test_coloured_pixels(self):
        """The picture the view draws holds the pattern colour where the pattern is strong."""
        data = textures.colored_pixels("wood_oak", (0.0, 0.0, 1.0), (1.0, 1.0, 1.0), 32)
        self.assertEqual(len(data), 32 * 32 * 4)
        strong = [
            data[i : i + 4] for i in range(0, len(data), 4) if data[i + 3] > 200 and data[i] < 255
        ]
        self.assertTrue(strong)
        self.assertTrue(all(tuple(px[:3]) == (0, 0, 255) for px in strong))
        self.assertIs(textures.colored_pixels("wood_oak", (0.0, 0.0, 1.0), (1.0, 1.0, 1.0), 32), data)

    def test_the_default_inks_keep_the_old_contrast(self):
        """Without a pattern colour, the darkest spot is as dark as before (only its hue and
        richness changed) and the lightest as light."""
        for name in textures.names():
            low, high = textures.value_range(name)
            dark, light = textures.inks(name, self.OAK)
            old_dark = textures.blend(self.OAK, low)
            old_light = textures.blend(self.OAK, high)
            self.assertAlmostEqual(max(dark), max(old_dark), 2, name)
            if high > 0:
                self.assertAlmostEqual(sum(light), sum(old_light), 1, name)

    def test_shade_uses_the_inks(self):
        at = textures.function("wood_oak")
        low, _high = textures.value_range("wood_oak")
        for i in range(400):
            u, v = (i % 20) / 20.0, (i // 20) / 20.0
            if at(u, v) < low * 0.9:
                shaded = textures.shade("wood_oak", self.OAK, u, v, (0.0, 0.0, 1.0))
                self.assertGreater(shaded[2], shaded[0])
                return
        self.fail("no strong grain found")


if __name__ == "__main__":
    unittest.main()
