# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's own settings (fission180/vr_settings_core.py): the void (background) colour Virtual
Desktop can key out, black by default, and the resolution scale. Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_settings_core as core  # noqa: E402


class Backgrounds(unittest.TestCase):
    def test_the_five_colours_in_order(self):
        self.assertEqual([b[0] for b in core.BACKGROUNDS], ["black", "green", "blue", "magenta", "white"])
        self.assertEqual(core.rgb("black"), (0, 0, 0))
        self.assertEqual(core.rgb("green"), (0, 255, 0))
        self.assertEqual(core.rgb("blue"), (0, 0, 255))
        self.assertEqual(core.rgb("magenta"), (255, 0, 255))
        self.assertEqual(core.rgb("white"), (255, 255, 255))

    def test_every_colour_has_a_label(self):
        for key, label, colour in core.BACKGROUNDS:
            self.assertTrue(label and label[0].isupper(), key)
            self.assertEqual(len(colour), 3)

    def test_black_is_the_default(self):
        self.assertEqual(core.DEFAULT_BACKGROUND, "black")
        self.assertEqual(core.clean_background(None), "black")
        self.assertEqual(core.clean_background(""), "black")
        self.assertEqual(core.clean_background("purple"), "black")
        self.assertEqual(core.clean_background(" Green "), "green")
        self.assertEqual(core.rgb("nonsense"), (0, 0, 0))

    def test_rgb01(self):
        self.assertEqual(core.rgb01("green"), (0.0, 1.0, 0.0))
        self.assertEqual(core.rgb01("black"), (0.0, 0.0, 0.0))

    def test_colour_from_a_name_or_numbers(self):
        self.assertEqual(core.colour_of("magenta"), ("magenta", (1.0, 0.0, 1.0)))
        self.assertEqual(core.colour_of((0, 255, 0)), ("green", (0.0, 1.0, 0.0)))  # 0..255
        self.assertEqual(core.colour_of((0.0, 1.0, 0.0)), ("green", (0.0, 1.0, 0.0)))  # 0..1
        key, rgb = core.colour_of((0.5, 0.25, 0.0))
        self.assertIsNone(key)  # not one of the five: used, but not remembered by name
        self.assertEqual(rgb, (0.5, 0.25, 0.0))
        self.assertEqual(core.colour_of((128, 0, 0))[1], (128 / 255.0, 0.0, 0.0))
        self.assertEqual(core.colour_of("#00ff00"), ("green", (0.0, 1.0, 0.0)))
        self.assertEqual(core.colour_of(None), ("black", (0.0, 0.0, 0.0)))
        self.assertEqual(core.colour_of("nonsense"), ("black", (0.0, 0.0, 0.0)))
        self.assertEqual(core.colour_of((300, -5, 0)), (None, (1.0, 0.0, 0.0)))  # 0..255, clamped
        self.assertEqual(core.colour_of((1.0, -1.0, 0.5)), (None, (1.0, 0.0, 0.5)))  # 0..1, clamped

    def test_alpha_see_through_only_for_black_on_a_see_through_runtime(self):
        self.assertEqual(core.alpha("black", "alpha"), 0.0)
        self.assertEqual(core.alpha("black", "opaque"), 1.0)
        self.assertEqual(core.alpha("green", "alpha"), 1.0)
        self.assertEqual(core.alpha("black", None), 1.0)


class ResolutionScale(unittest.TestCase):
    def test_default_and_limits(self):
        self.assertEqual(core.DEFAULT_RESOLUTION_SCALE, 1.0)
        self.assertEqual(core.clean_scale(None), 1.0)
        self.assertEqual(core.clean_scale("x"), 1.0)
        self.assertEqual(core.clean_scale(0.75), 0.75)
        self.assertEqual(core.clean_scale("0.6"), 0.6)
        self.assertEqual(core.clean_scale(0.1), 0.5)
        self.assertEqual(core.clean_scale(3.0), 1.0)
        self.assertEqual(core.clean_scale(float("nan")), 1.0)


if __name__ == "__main__":
    unittest.main()
