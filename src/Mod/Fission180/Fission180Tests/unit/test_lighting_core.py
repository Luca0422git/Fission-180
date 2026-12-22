# SPDX-License-Identifier: LGPL-2.1-or-later
"""The environments' lights and the shadow picture's maths, against numbers worked out by hand."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from fission180 import lighting_core as core
from fission180 import nav_core


def apply(rows, p):
    v = tuple(p) + (1.0,)
    return [sum(a * b for a, b in zip(row, v)) for row in rows[:3]]


class Rigs(unittest.TestCase):
    def test_every_environment_but_theme_has_lights(self):
        self.assertEqual(
            sorted(core.RIGS), sorted(n for n in nav_core.ENVIRONMENT_NAMES if n != "Theme")
        )
        self.assertEqual(core.rig("Theme"), [])

    def test_lights_are_unit_and_few_enough_for_opengl(self):
        for name, lights in core.RIGS.items():
            # OpenGL has 8; FreeCAD's fill light and a spare for VR stay free
            self.assertTrue(1 < len(lights) <= 5, name)
            for direction, strength, colour in lights:
                self.assertAlmostEqual(sum(c * c for c in direction), 1.0, 9)
                self.assertTrue(0 < strength <= 1 and all(0 <= c <= 1 for c in colour), name)
            self.assertLess(lights[0][0][2], 0, "%s: the key light comes from above" % name)

    def test_soft_light_top_by_hand(self):
        # straight down 0.51, and three at z = -0.25: 0.26 * 0.25 / sqrt(1 + 0.25^2) each
        # (0.5^2 + 0.87^2 = 1.0069 for two of them)
        one = 0.26 * 0.25 / math.sqrt(1.0625)
        two = 0.26 * 0.25 / math.sqrt(0.25 + 0.7569 + 0.0625)
        for got in core.brightness("Soft Light", (0, 0, 1)):
            self.assertAlmostEqual(got, 0.51 + one + 2 * two, 9)

    def test_soft_is_even_and_sharp_is_not(self):
        def sides(name):
            found = []
            for turn in range(0, 360, 30):
                a = math.radians(turn)
                found.append(core.brightness(name, (math.cos(a), math.sin(a), 0.0))[0])
            return max(found) - min(found)

        self.assertLess(sides("Soft Light"), 0.05)
        self.assertGreater(sides("Sharp Highlights"), 0.35)
        # a highlight is as bright as its light
        strongest = [max(l[1] for l in core.rig(n)) for n in ("Sharp Highlights", "Soft Light")]
        self.assertGreater(strongest[0], 1.9 * strongest[1])

    def test_warm_is_red_cool_is_blue(self):
        r, _g, b = core.brightness("Warm Light", (0, 0, 1))
        self.assertGreater(r, b * 1.2)
        r, _g, b = core.brightness("Cool Light", (0, 0, 1))
        self.assertGreater(b, r * 1.1)

    def test_no_top_is_burnt_out(self):
        for name in core.RIGS:
            # seen from the isometric corner the front lamp meets the top at about 1 / sqrt(3)
            top = max(core.brightness(name, (0, 0, 1))) + core.front(name) / math.sqrt(3)
            self.assertTrue(0.5 < top < 1.3, (name, top))

    def test_the_lamp_beside_the_camera(self):
        self.assertEqual(core.front("Theme"), 0.0)
        self.assertAlmostEqual(sum(c * c for c in core.FRONT), 1.0, 3)
        self.assertLess(core.front("Rim Highlights"), core.front("Photo Booth"))


class ShadowPicture(unittest.TestCase):
    def test_straight_down(self):
        rows = core.shadow_matrix((0, 0, -1), (10, 20, 5), 50.0)
        self.assertEqual([round(c, 9) for c in apply(rows, (10, 20, 5))], [0.5, 0.5, 0.5])
        # 50 up is nearest the light (depth 0), 50 down the far side
        self.assertAlmostEqual(apply(rows, (10, 20, 55))[2], 0.0)
        self.assertAlmostEqual(apply(rows, (10, 20, -45))[2], 1.0)

    def test_points_on_one_ray_share_a_pixel(self):
        d = core.THEME_KEY
        rows = core.shadow_matrix(d, (0, 0, 0), 30.0)
        a = apply(rows, (3, -4, 5))
        b = apply(rows, tuple(p + 12.0 * c for p, c in zip((3, -4, 5), d)))
        self.assertAlmostEqual(a[0], b[0])
        self.assertAlmostEqual(a[1], b[1])
        self.assertAlmostEqual(b[2] - a[2], 12.0 / 60.0)

    def test_axes_are_right_handed(self):
        for d in ((0, 0, -1), core.THEME_KEY, (1, 0, 0)):
            right, up, back = core.axes(d)
            self.assertEqual(
                [round(c, 9) for c in core._cross(right, up)], [round(c, 9) for c in back]
            )


class Weak(unittest.TestCase):
    def run_frames(self, ms, views):
        budget, drawn = core.Budget(), []
        for view in views:
            go = budget.wants(view)
            drawn.append(go)
            if go:
                budget.frames += 1
                if budget.measure_now():
                    budget.spent(ms)
        return drawn

    def test_quick_card_always_draws(self):
        self.assertEqual(self.run_frames(2.0, range(10)), [True] * 10)

    def test_slow_card_rests_while_turning(self):
        # two frames to know the cost, then none while the view turns, again once it rests
        got = self.run_frames(40.0, [0, 0, 0, 1, 2, 3, 3, 3])
        self.assertEqual(got, [True, True, True, False, False, False, True, True])

    def test_compiling_is_not_the_cost(self):
        budget = core.Budget()
        for ms in (90.0, 3.0, 3.0):
            budget.frames += 1
            budget.spent(ms)
        self.assertFalse(budget.slow())


if __name__ == "__main__":
    unittest.main()
