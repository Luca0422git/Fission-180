# SPDX-License-Identifier: LGPL-2.1-or-later
"""How VR sizes the design's pixel-sized handles (fission180/vr_scene_core.py; VR round 2, W1): a
handle pixel is DEG_PER_PX degrees in the headset at any distance and zoom, the eye pixel the
probe measures, a grab reach in the pointer camera's pixels. Runs without FreeCAD."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_math as m  # noqa: E402
from fission180 import vr_scene_core as core  # noqa: E402


class HandlePixel(unittest.TestCase):
    def test_a_handle_pixel_is_the_same_angle_at_any_distance_and_zoom(self):
        for depth in (0.1, 0.45, 2.0):
            for scale in (0.05, 1.0, 6.0):
                mm = core.mm_per_px(depth, scale)
                angle = math.degrees(math.atan(mm * scale / 1000.0 / depth))
                self.assertAlmostEqual(angle, core.DEG_PER_PX, places=6, msg=(depth, scale))

    def test_extrudes_arrow_is_a_comfortable_size(self):
        # 32 px on the desktop: about 2 cm long at 45 cm, at true size (Luca could not see it)
        length = 32.0 * core.mm_per_px(0.45, 1.0)
        self.assertTrue(15.0 < length < 30.0, length)

    def test_zoomed_in_the_handle_is_smaller_in_the_designs_millimetres(self):
        self.assertAlmostEqual(core.mm_per_px(0.5, 2.0), core.mm_per_px(0.5, 1.0) / 2.0)

    def test_nothing_nearer_than_the_near_plane(self):
        self.assertEqual(core.mm_per_px(-1.0, 1.0), core.mm_per_px(core.MIN_DEPTH_M, 1.0))
        self.assertGreater(core.mm_per_px(0.0, 1.0), 0.0)

    def test_depth_is_along_where_the_head_looks(self):
        head = (0.0, 1.6, 0.0)
        forward = m.forward((0.0, 0.0, 0.0, 1.0))  # -Z
        self.assertAlmostEqual(core.depth_ahead((0.3, 1.2, -0.5), head, forward), 0.5)
        self.assertAlmostEqual(core.depth_ahead((0.0, 1.6, 0.5), head, forward), -0.5)


class EyePixel(unittest.TestCase):
    def test_the_probe_says_how_wide_an_eye_pixel_is(self):
        self.assertAlmostEqual(core.measured_tan_per_px(0.0036, 0.5), 0.0072)

    def test_nonsense_is_not_taken(self):
        for value, depth in ((0.0, 1.0), (-1.0, 1.0), (1.0, 1.0), (1e-9, 1.0), (0.001, 0.0), ("x", 1.0),
                             (float("inf"), 1.0)):
            self.assertIsNone(core.measured_tan_per_px(value, depth), (value, depth))

    def test_before_a_measure_a_wide_view_over_the_eye_pixels(self):
        self.assertAlmostEqual(core.default_tan_per_px(2400), 0.001)
        self.assertAlmostEqual(core.default_tan_per_px(None), core.DEFAULT_FOV_TAN / core.DEFAULT_EYE_PX)


class Reach(unittest.TestCase):
    def test_a_reach_in_the_pointer_cameras_pixels(self):
        self.assertAlmostEqual(core.stretch(0.35, 1.2), 0.35 / 1.2)
        for bad in ((None, 1.0), (1.0, 0.0), (0.0, 1.0), (float("inf"), 1.0)):
            self.assertEqual(core.stretch(*bad), 1.0, bad)

    def test_the_on_top_layer_lies_between_the_panels_and_the_design(self):
        from fission180 import vr_room_core

        lo, hi = core.ON_TOP_RANGE
        self.assertEqual(lo, vr_room_core.UI_DEPTH[1])
        self.assertTrue(lo < hi < 1.0)


if __name__ == "__main__":
    unittest.main()
