# SPDX-License-Identifier: LGPL-2.1-or-later
"""The pointer camera's maths (fission180/vr_pointer_core.py): a camera whose ray through one
pixel of the 3D view is exactly the VR laser, how big a pixel is where the laser hits, the
virtual mouse that moves on the view as the laser moves (and holds still for a click).
Runs without FreeCAD.

The pixel conventions are FreeCAD's own (checked in the real program by the vr_pointer
scenario): Quarter turns a widget pixel (x, y) into Coin's (x, h - y - 1); a Coin pixel's ray is
the camera's view volume at (px / W, py / H), stretched by the view's aspect
(View3DInventorViewer::getNormalizedPosition); Coin's own pick uses the same."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_math as m  # noqa: E402
from fission180 import vr_pointer_core as core  # noqa: E402

WIDE = core.Viewport(1538, 770)  # the sandbox's 3D view (Coin pixels, device ratio 1)
TALL = core.Viewport(600, 900)
HIDPI = core.Viewport(1538, 770, ratio=1.25)


def near(a, b, tol=1e-6):
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(abs(x - y) < tol for x, y in zip(a, b))
    return abs(a - b) < tol


def on_ray(point, origin, direction, tol=1e-6):
    """The distance of point from the line through origin along direction."""
    w = m.sub(point, origin)
    along = m.dot(w, direction)
    return m.length(m.sub(w, m.mul(direction, along))) < tol


class Pixels(unittest.TestCase):
    def test_quarter_flips_y(self):
        self.assertEqual(WIDE.coin(769, 385), (769, 384))
        self.assertEqual(WIDE.centre(), (769, 385))

    def test_normalized_follows_freecad(self):
        # Coin's middle pixel (769, 385) is the widget's (769, 384): (0.5, 0.5); x is
        # stretched by the aspect
        self.assertTrue(near(WIDE.normalized(769, 384), (0.5, 0.5)))
        nx, ny = WIDE.normalized(769 + 10, 384 - 7)
        self.assertTrue(near((nx - 0.5) * 1538 / (1538 / 770.0), 10.0, 1e-9))
        self.assertTrue(near((ny - 0.5) * 770, 7.0, 1e-9))
        # a tall view stretches y
        nx, ny = TALL.normalized(300 + 10, 449 - 7)
        self.assertTrue(near((nx - 0.5) * 600, 10.0, 1e-9))
        self.assertTrue(near((ny - 0.5) * 900 * (600 / 900.0), 7.0, 1e-9))

    def test_hidpi_widget_pixels(self):
        # a widget pixel is 1.25 Coin pixels; the widget is 1538 / 1.25 wide; Quarter keeps
        # whole Coin pixels (it multiplies a pixel of shorts)
        self.assertEqual(HIDPI.widget_size(), (1230, 616))
        self.assertEqual(HIDPI.coin(100, 0), (125, 768))


class CameraRay(unittest.TestCase):
    """The camera made for a pixel sends exactly the laser through that pixel."""

    def check(self, kind, vp, pixel, origin=(10.0, -200.0, 80.0), direction=(0.1, 1.0, -0.35)):
        direction = m.normalized(direction)
        cam = core.camera_for(kind, origin, direction, 3.0, 5.0, 150.0, vp, pixel)
        start, d = cam.ray(vp, *pixel)
        self.assertTrue(near(d, direction, 1e-9), (d, direction))
        self.assertTrue(on_ray(start, origin, direction, 1e-6))
        # the ray starts at the controller or in front of it, never behind
        self.assertGreaterEqual(m.dot(m.sub(start, origin), direction), -1e-9)
        return cam

    def test_perspective_centre(self):
        cam = self.check("perspective", WIDE, WIDE.centre())
        self.assertTrue(near(cam.position, (10.0, -200.0, 80.0)))

    def test_perspective_off_centre(self):
        self.check("perspective", WIDE, (100, 700))
        self.check("perspective", TALL, (590, 3))
        self.check("perspective", HIDPI, (1000, 20))

    def test_orthographic(self):
        self.check("orthographic", WIDE, WIDE.centre())
        self.check("orthographic", WIDE, (5, 760))
        self.check("orthographic", TALL, (12, 880))

    def test_laser_straight_down(self):
        # up cannot be the design's +Z: another up is found, nothing breaks
        self.check("perspective", WIDE, WIDE.centre(), direction=(0.0, 0.0, -1.0))
        self.check("orthographic", WIDE, (3, 4), direction=(0.0, 0.0, 1.0))


class PixelSize(unittest.TestCase):
    """FreeCAD's pick radius (pixels) covers pick_mm where the laser hits."""

    def test_perspective_at_the_hit(self):
        cam = core.camera_for("perspective", (0, 0, 0), (0, 1, 0), 3.0, 5.0, 150.0, WIDE, WIDE.centre())
        # (the middle pixel's ray is a hair off the camera's axis: 1e-4)
        self.assertTrue(near(cam.mm_per_px(WIDE, (0, 150.0, 0)) * 5.0, 3.0, 1e-4))
        # perspective: twice as far, twice as big
        self.assertTrue(near(cam.mm_per_px(WIDE, (0, 300.0, 0)) * 5.0, 6.0, 1e-4))

    def test_orthographic_everywhere(self):
        cam = core.camera_for("orthographic", (0, 0, 0), (0, 1, 0), 3.0, 5.0, 150.0, TALL, TALL.centre())
        self.assertTrue(near(cam.mm_per_px(TALL, (0, 40.0, 0)) * 5.0, 3.0, 1e-9))
        self.assertTrue(near(cam.half * 2.0, 3.0 / 5.0 * 600, 1e-9))

    def test_pixels_line_up(self):
        # moving one pixel moves the ray by one pixel's size at the hit
        vp = WIDE
        cam = core.camera_for("perspective", (0, 0, 0), (0, 1, 0), 3.0, 5.0, 150.0, vp, vp.centre())
        a = cam.project(vp, (0.0, 150.0, 0.0))
        b = cam.project(vp, (6.0, 150.0, 0.0))  # 6 mm = 10 pixels of 0.6 mm
        self.assertTrue(near(math.hypot(b[0] - a[0], b[1] - a[1]), 10.0, 1e-3), (a, b))

    def test_wide_angle_kept_below_half_a_turn(self):
        cam = core.camera_for("perspective", (0, 0, 0), (0, 1, 0), 50.0, 5.0, 1.0, WIDE, WIDE.centre())
        self.assertLess(math.atan(cam.half) * 2.0, math.radians(170.0))

    def test_planes(self):
        cam = core.camera_for("perspective", (0, 0, 0), (0, 1, 0), 3.0, 5.0, 150.0, WIDE, WIDE.centre())
        self.assertGreater(cam.near, 0.0)
        self.assertLess(cam.near, 3.0)
        self.assertGreater(cam.far, 150.0 * 100)
        self.assertTrue(near(cam.focal, 150.0))


class Projection(unittest.TestCase):
    def test_round_trip(self):
        for kind in ("perspective", "orthographic"):
            for vp in (WIDE, TALL, HIDPI):
                cam = core.camera_for(kind, (5, -100, 30), m.normalized((0.2, 1, -0.1)), 2.0, 5.0, 120.0, vp, (40, 50))
                for pixel in ((40, 50), (300, 200), (2, 3)):
                    start, d = cam.ray(vp, *pixel)
                    point = m.add(start, m.mul(d, 90.0))
                    # (hi-DPI: Quarter keeps whole Coin pixels, so within one Coin pixel)
                    tol = 1e-6 if vp.ratio == 1.0 else 1.0 / vp.ratio
                    self.assertTrue(near(cam.project(vp, point), pixel, tol), (kind, pixel))

    def test_behind_the_camera(self):
        cam = core.camera_for("perspective", (0, 0, 0), (0, 1, 0), 3.0, 5.0, 150.0, WIDE, WIDE.centre())
        self.assertIsNone(cam.project(WIDE, (0, -10.0, 0)))


class VirtualMouse(unittest.TestCase):
    """The mouse position the pointer's events carry: it moves as the laser moves (pixels of the
    pointer camera), comes back to the middle when it drifts far with no button down, stays put
    for a click while the laser shakes a little, and never leaves the view."""

    def setUp(self):
        self.vp = WIDE
        self.cam = core.camera_for("orthographic", (0, -200, 0), (0, 1, 0), 3.0, 5.0, 200.0, WIDE, WIDE.centre())

    def test_follows_the_laser(self):
        # 6 mm to the right at the hit is 10 pixels (0.6 mm a pixel)
        px = core.next_pixel(self.cam, self.vp, (6.0, -200.0, 0.0), (0, 1, 0), 200.0)
        self.assertEqual(px, (769 + 10, 385))
        px = core.next_pixel(self.cam, self.vp, (0.0, -200.0, 3.0), (0, 1, 0), 200.0)
        self.assertEqual(px, (769, 385 - 5))  # up in the design is up on the screen

    def test_recentres_when_far_without_a_button(self):
        px = core.next_pixel(self.cam, self.vp, (400.0, -200.0, 0.0), (0, 1, 0), 200.0)
        self.assertEqual(px, self.vp.centre())

    def test_held_keeps_far_and_stays_in_the_view(self):
        px = core.next_pixel(self.cam, self.vp, (400.0, -200.0, 0.0), (0, 1, 0), 200.0, held=True)
        self.assertEqual(px, (769 + 667, 385))
        px = core.next_pixel(self.cam, self.vp, (4000.0, -200.0, -4000.0), (0, 1, 0), 200.0, held=True)
        self.assertEqual(px, (1537, 769))

    def test_click_slop(self):
        self.assertTrue(core.within_slop(self.cam, self.vp, (769, 385), (1.0, -200.0, 0.5), (0, 1, 0), 200.0))
        self.assertFalse(core.within_slop(self.cam, self.vp, (769, 385), (3.0, -200.0, 0.0), (0, 1, 0), 200.0))

    def test_a_trigger_pulls_jerk_is_still_a_click(self):
        """Luca: "it takes two clicks to select a face": the controller jerks a degree or two
        when the trigger is pulled; a young press stays a click through that, a drag does not."""
        start, ahead = (0.0, 0.0, 0.0), (0.0, 1.0, 0.0)
        jerked = m.normalized((math.tan(math.radians(1.2)), 1.0, 0.0))
        turned = m.normalized((math.tan(math.radians(3.0)), 1.0, 0.0))
        pick = 6.0
        self.assertTrue(core.click_still(start, ahead, start, jerked, pick, 0.1))
        self.assertTrue(core.click_still(start, ahead, (4.0, 0.0, 0.0), ahead, pick, 0.1))
        self.assertFalse(core.click_still(start, ahead, start, turned, pick, 0.1))  # a drag
        self.assertFalse(core.click_still(start, ahead, (10.0, 0.0, 0.0), ahead, pick, 0.1))  # moved
        self.assertFalse(core.click_still(start, ahead, start, jerked, pick, core.CLICK_S))  # held: slow drag
        self.assertFalse(core.click_still(None, None, start, jerked, pick, 0.1))

    def test_no_camera_yet(self):
        self.assertEqual(core.next_pixel(None, self.vp, (0, 0, 0), (0, 1, 0), 200.0), self.vp.centre())


class Up(unittest.TestCase):
    def test_carried_along(self):
        up = core.carry_up((0.0, 0.0, 1.0), m.normalized((0.0, 1.0, 0.2)))
        self.assertTrue(near(m.dot(up, m.normalized((0.0, 1.0, 0.2))), 0.0))
        self.assertGreater(up[2], 0.9)

    def test_never_along_the_laser(self):
        up = core.carry_up((0.0, 0.0, 1.0), (0.0, 0.0, 1.0))
        self.assertTrue(near(m.length(up), 1.0))
        self.assertTrue(near(m.dot(up, (0.0, 0.0, 1.0)), 0.0))


class StickZoom(unittest.TestCase):
    def test_factor(self):
        self.assertIsNone(core.zoom_factor(0.2, 0.1))
        self.assertTrue(near(core.zoom_factor(0.8, 0.1), math.exp(0.8 * 0.1 * core.ZOOM_RATE)))
        self.assertLess(core.zoom_factor(-0.8, 0.1), 1.0)  # pulled back: smaller


if __name__ == "__main__":
    unittest.main()
