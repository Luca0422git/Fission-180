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

    def test_blending_takes_the_axis_a_face_looks_along(self):
        """A face looking along an axis takes that projection alone; one at 45 degrees
        between two takes both, half each; weights always add up to 1."""
        self.assertEqual(mapping.axis_weights((0.0, 0.0, 1.0)), [(2, 1.0)])
        self.assertEqual(mapping.axis_weights((0.0, -3.0, 0.0)), [(1, 1.0)])
        both = dict(mapping.axis_weights((0.0, 1.0, 1.0)))
        self.assertAlmostEqual(both[1], 0.5)
        self.assertAlmostEqual(both[2], 0.5)
        tilted = dict(mapping.axis_weights((0.0, math.sin(0.35), math.cos(0.35))))
        self.assertEqual(list(tilted), [2])  # 20 degrees off Z: Z alone (no blur)
        for n in ((0.3, 0.5, 0.8), (1, 1, 1), (-0.2, 0.9, -0.4)):
            self.assertAlmostEqual(sum(w for _i, w in mapping.axis_weights(n)), 1.0)
        self.assertEqual(mapping.signed_axis(1, (0.2, -0.9, 0.1)), (0.0, -1.0, 0.0))

    def test_blended_projections_meet_across_an_edge(self):
        """Over a rounded edge (a fillet) the top's projection and the fillet's are one
        projection along Z: a point gets the same spot of the pattern from both faces."""
        top = [(10.0, 0.0, 10.0), (10.0, 30.0, 10.0), (0.0, 0.0, 10.0)]
        fillet = [(10.0, 0.0, 10.0), (11.0, 0.0, 9.8), (10.0, 30.0, 10.0)]
        a = mapping.triangle_uvs(top, {}, SIZE, 0.0, ("plane", (0, 0, 1)), MIDDLE, 25.0)
        b = mapping.triangle_uvs(fillet, {}, SIZE, 0.0, ("plane", (0, 0, 1)), MIDDLE, 25.0)
        for x, y in ((a[0], b[0]), (a[1], b[2])):
            self.assertAlmostEqual(x[0], y[0], 9)
            self.assertAlmostEqual(x[1], y[1], 9)


class OldDesigns(unittest.TestCase):
    """Bodies saved before mapping VERSION 2 are drawn with the first arithmetic, exactly."""

    TOP = [(0.0, 0.0, 10.0), (40.0, 0.0, 10.0), (40.0, 30.0, 10.0)]

    def test_the_old_offset_and_origin(self):
        options = {"offset_u": 5.0, "offset_v": -10.0}
        old = mapping.triangle_uvs(self.TOP, options, 10.0, face=TOP, middle=MIDDLE, legacy=True)
        self.assertAlmostEqual(old[0][0], 0.5)  # (measured from the design's origin, +offset)
        self.assertAlmostEqual(old[0][1], -1.0)
        new = mapping.triangle_uvs(self.TOP, options, 10.0, face=TOP, middle=MIDDLE)
        self.assertNotAlmostEqual(new[0][0], old[0][0])

    def test_the_old_turn(self):
        old = mapping.triangle_uvs(
            self.TOP, {"rotation": 30.0}, 10.0, 15.0, TOP, MIDDLE, legacy=True
        )
        u, v = mapping.rotated(40.0, 0.0, 45.0)
        self.assertAlmostEqual(old[1][0], u / 10.0)
        self.assertAlmostEqual(old[1][1], v / 10.0)

    def test_the_old_way_ignores_solid_wood(self):
        solid = mapping.solid_axes(EXTENT)
        a = mapping.triangle_uvs(self.TOP, {}, 10.0, 0.0, TOP, MIDDLE, 25.0, solid, legacy=True)
        b = mapping.triangle_uvs(self.TOP, {}, 10.0, 0.0, TOP, MIDDLE, 25.0, legacy=True)
        self.assertEqual(a, b)
        self.assertEqual(mapping.VERSION, 2)


class OldBodiesConverted(unittest.TestCase):
    """An old body moved to today's arithmetic (its first new look or map) keeps its pattern
    where it was: converted_v1 gives the map that draws it in the same place."""

    OLD = {"offset_u": 7.5, "offset_v": -3.0, "rotation": 25.0, "scale": 80.0}
    SIDE_X = ("plane", (1.0, 0.0, 0.0))
    POINTS_TOP = [(3.0, 4.0, 10.0), (37.0, 2.0, 10.0), (20.0, 29.0, 10.0)]
    POINTS_SIDE = [(40.0, 3.0, 1.0), (40.0, 27.0, 9.0), (40.0, 15.0, 5.0)]

    def same_everywhere(self, options, face, points, solid=None, look_rotation=10.0):
        new = mapping.converted_v1(options, MIDDLE, EXTENT, (0, 0, 1), solid)
        size = mapping.repeat_mm(SIZE, 100.0, options.get("scale", 100.0))
        old_uv = mapping.triangle_uvs(points, options, size, look_rotation, face, MIDDLE, 25.0, legacy=True)
        new_uv = mapping.triangle_uvs(points, new, size, look_rotation, face, MIDDLE, 25.0, solid=solid)
        return old_uv, new_uv

    def assertSame(self, a, b, what):
        for x, y in zip(a, b):
            self.assertAlmostEqual(x[0], y[0], 6, what)
            self.assertAlmostEqual(x[1], y[1], 6, what)

    def test_planar_exactly(self):
        for axis, face, points in (("z", TOP, self.POINTS_TOP), ("x", self.SIDE_X, self.POINTS_SIDE)):
            options = dict(self.OLD, projection="planar", axis=axis)
            old, new = self.same_everywhere(options, face, points)
            self.assertSame(old, new, axis)

    def test_cylindrical_and_spherical_exactly(self):
        for kind in ("cylindrical", "spherical"):
            options = dict(self.OLD, projection=kind, axis="z")
            old, new = self.same_everywhere(options, None, self.POINTS_SIDE)
            self.assertSame(old, new, kind)

    def test_automatic_exactly_on_the_side_it_shows_most(self):
        for kind in ("automatic", "box"):
            options = dict(self.OLD, projection=kind)
            old, new = self.same_everywhere(options, TOP, self.POINTS_TOP)
            self.assertSame(old, new, kind)

    def test_a_default_map_converts_too(self):
        """A body with no map was drawn from the design's origin: converted, it keeps that."""
        old, new = self.same_everywhere({}, TOP, self.POINTS_TOP)
        self.assertSame(old, new, "default")

    def test_wood_matched_at_the_middle_of_its_top(self):
        solid = mapping.solid_axes(EXTENT)
        options = dict(self.OLD, projection="automatic")
        centre = [(20.0, 15.0, 10.0), (20.5, 15.0, 10.0), (20.0, 15.5, 10.0)]
        old, new = self.same_everywhere(options, TOP, centre, solid)
        self.assertSame(old[:1], new[:1], "the middle of the top")
        # along the grain (X on this board) the pattern moves the same way as before
        du_old = (old[1][0] - old[0][0], old[1][1] - old[0][1])
        du_new = (new[1][0] - new[0][0], new[1][1] - new[0][1])
        self.assertAlmostEqual(du_old[0], du_new[0], 6)
        self.assertAlmostEqual(du_old[1], du_new[1], 6)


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
