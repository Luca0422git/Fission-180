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


class DimensionText(unittest.TestCase):
    """FreeCAD's dimension labels (SoDatumLabel) size their text from the camera's focal distance:
    one eye pixel `focal` room metres ahead, taken as the design's mm. VR tells them a focal
    distance that makes a label pixel a handle pixel."""

    def test_a_label_pixel_is_a_handle_pixel_at_the_labels_distance(self):
        for tan in (0.0004, 0.001, 0.0016):  # (an eye pixel one metre ahead, as the probe measures)
            for depth in (0.2, 0.5, 3.0):
                for scale in (0.05, 1.0, 6.0):
                    focal = core.label_focal(depth, scale, tan)
                    label_mm = focal * tan  # SoDatumLabel::getScaleFactor in VR
                    self.assertAlmostEqual(label_mm, core.mm_per_px(depth, scale), places=9)
                    angle = math.degrees(math.atan(label_mm * scale / 1000.0 / depth))
                    self.assertAlmostEqual(angle, core.DEG_PER_PX, places=6)

    def test_the_text_luca_could_not_see_is_readable(self):
        # the sketch's dimension text is ~20 desktop pixels high: about 1.6 degrees in the
        # headset, 1.4 cm at arm's length (FreeCAD's own focal distance gave 0.1 mm)
        height_mm = 20.0 * core.mm_per_px(0.5, 1.0)
        self.assertTrue(10.0 < height_mm < 20.0, height_mm)
        camera_default = 5.0  # (SoCamera's focalDistance: the eye cameras never set it)
        self.assertLess(20.0 * camera_default * 0.001, 0.2)

    def test_no_focal_distance_without_an_eye_pixel(self):
        for tan in (0.0, -1.0, None, "x", float("inf")):
            self.assertIsNone(core.label_focal(0.5, 1.0, tan), tan)

    def test_a_constraint_icons_offset_is_the_same_angle_at_any_distance_and_zoom(self):
        # FreeCAD moves an icon off its line by units of 0.02 of the 3D view's height (20 pixels
        # in a 1000-pixel view); in VR a unit is ICON_UNIT_PX handle pixels
        for depth in (0.2, 0.5, 3.0):
            for scale in (0.05, 1.0, 6.0):
                mm = core.icon_unit_mm(depth, scale)
                self.assertAlmostEqual(mm, core.ICON_UNIT_PX * core.mm_per_px(depth, scale), places=9)
                angle = math.degrees(math.atan(mm * scale / 1000.0 / depth))
                self.assertAlmostEqual(angle, core.ICON_UNIT_PX * core.DEG_PER_PX, places=2)
        self.assertEqual(core.ICON_UNIT_PX, 20.0)

    def test_the_labels_middle(self):
        self.assertEqual(core.middle([(0.0, 0.0, 0.0), (2.0, 4.0, -6.0)]), (1.0, 2.0, -3.0))
        self.assertIsNone(core.middle([]))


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



class SeenAxes(unittest.TestCase):
    """Which way a callout's leader points in the headset: right and up of its pin as it is seen."""

    def near(self, got, want):
        for g, w in zip(got, want):
            self.assertAlmostEqual(g, w, places=6)

    def test_straight_ahead_and_from_the_side(self):
        right, up = core.seen_axes((0.0, 1.5, -1.0), (0.0, 1.5, 0.0))
        self.near(right, (1.0, 0.0, 0.0))
        self.near(up, (0.0, 1.0, 0.0))
        right, up = core.seen_axes((0.0, 1.5, -1.0), (1.0, 1.5, -1.0))  # (seen from its right)
        self.near(right, (0.0, 0.0, -1.0))
        self.near(up, (0.0, 1.0, 0.0))

    def test_looking_down_on_it_up_is_away_from_the_head(self):
        right, up = core.seen_axes((0.0, 0.7, -0.5), (0.0, 1.7, 0.0))
        self.near(right, (1.0, 0.0, 0.0))
        self.assertGreater(up[1], 0.0)
        self.assertLess(up[2], -0.5)
        for head in ((0.0, 1.7, 0.0), (0.0, 0.7, 0.0)):  # (straight below, and the head in it)
            right, up = core.seen_axes((0.0, 0.7, 0.0), head)
            self.assertAlmostEqual(math.hypot(*right), 1.0)
            self.assertAlmostEqual(math.hypot(*up), 1.0)


class FlatSide(unittest.TestCase):
    """Create Sketch's plane squares in the headset: 120 handle pixels, 4 to 25 cm of the room."""

    def side(self, depth, scale=1.0):
        return core.flat_side(depth, scale, 120.0, 0.04, 0.25)

    def test_the_same_angle_near_and_far(self):
        self.assertAlmostEqual(self.side(1.0) / self.side(0.5), 2.0, places=6)
        self.assertAlmostEqual(math.degrees(math.atan2(self.side(0.5), 500.0)), 9.5, delta=0.3)

    def test_never_a_speck_nor_a_wall(self):
        self.assertAlmostEqual(self.side(0.0), 40.0)
        self.assertAlmostEqual(self.side(-1.0), 40.0)  # (behind the head)
        self.assertAlmostEqual(self.side(10.0), 250.0)

    def test_as_big_in_the_room_whatever_the_worlds_scale(self):
        for scale in (0.02, 0.2, 1.0, 5.0):
            for depth in (0.0, 0.6, 10.0):
                self.assertAlmostEqual(self.side(depth, scale) * scale, self.side(depth), places=6)


if __name__ == "__main__":
    unittest.main()
