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

    def test_a_press_that_grabbed_a_handle_is_a_drag_at_once(self):
        """Review (2026-12-12): a press that grabbed a drag handle (Extrude's arrow, Revolve's
        disc) is never held back as a click: a slow, precise drag of less than CLICK_DEG froze
        for CLICK_S and then jumped. Only presses on faces or empty space are forgiven the jerk."""
        start, ahead = (0.0, 0.0, 0.0), (0.0, 1.0, 0.0)
        nudged = m.normalized((math.tan(math.radians(0.5)), 1.0, 0.0))
        pick = 6.0
        self.assertTrue(core.click_still(start, ahead, start, nudged, pick, 0.1))  # (on a face)
        self.assertTrue(core.click_still(start, ahead, start, nudged, pick, 0.1, on_handle=False))
        self.assertFalse(core.click_still(start, ahead, start, nudged, pick, 0.1, on_handle=True))
        self.assertFalse(core.click_still(start, ahead, start, ahead, pick, 0.0, on_handle=True))

    def test_no_camera_yet(self):
        self.assertEqual(core.next_pixel(None, self.vp, (0, 0, 0), (0, 1, 0), 200.0), self.vp.centre())


def yawed(degrees):
    """Straight along +Y (the design's ahead in these tests), turned `degrees` about Z."""
    return m.normalized((math.tan(math.radians(degrees)), 1.0, 0.0))


class DoubleClicks(unittest.TestCase):
    """A second press of the same button within Qt's double-click time and DOUBLE_PX of the
    first (as the first press's camera sees the laser) is a double click: Qt makes those only
    out of a real mouse's presses (editing a placed sketch dimension needs one). The clock is
    driven (the VR frame's time), nothing waits."""

    def setUp(self):
        # 0.6 mm a pixel where the laser hits (VirtualMouse's camera)
        self.cam = core.camera_for("orthographic", (0, -200, 0), (0, 1, 0), 3.0, 5.0, 200.0, WIDE, WIDE.centre())
        self.first = (self.cam, WIDE.centre())

    def near(self, x_mm):
        """near(): the second press's laser x_mm to the right of the first's."""
        return lambda first: core.within_slop(first[0], WIDE, first[1], (x_mm, -200.0, 0.0), (0, 1, 0), 200.0,
                                              core.DOUBLE_PX)

    def test_two_quick_presses_at_one_spot(self):
        d = core.DoubleClick()
        self.assertFalse(d.press(10.0, "left", 0.4, self.first, self.near(0.0)))
        self.assertTrue(d.press(10.25, "left", 0.4, self.first, self.near(0.0)))

    def test_too_slow_is_two_clicks(self):
        d = core.DoubleClick()
        d.press(10.0, "left", 0.4, self.first)
        self.assertFalse(d.press(10.4, "left", 0.4, self.first), "the double-click time is a strict limit (Qt)")
        self.assertTrue(d.press(10.6, "left", 0.4, self.first), "the slow second press is the first of the next")

    def test_the_interval_is_qts(self):
        d = core.DoubleClick()
        d.press(0.0, "left", 0.7, self.first)
        self.assertTrue(d.press(0.6, "left", 0.7, self.first))

    def test_a_few_pixels_only(self):
        # DOUBLE_PX (6) pixels is 3.6 mm here: 3 mm is the same spot, 6 mm (10 pixels) is not
        d = core.DoubleClick()
        d.press(0.0, "left", 0.4, self.first)
        self.assertTrue(d.press(0.2, "left", 0.4, self.first, self.near(3.0)))
        d = core.DoubleClick()
        d.press(0.0, "left", 0.4, self.first)
        self.assertFalse(d.press(0.2, "left", 0.4, self.first, self.near(6.0)))

    def test_another_button_is_no_double_click(self):
        d = core.DoubleClick()
        d.press(0.0, "right", 0.4, self.first)
        self.assertFalse(d.press(0.1, "left", 0.4, self.first))
        self.assertTrue(d.press(0.2, "left", 0.4, self.first))

    def test_a_third_quick_press_is_a_single_click(self):
        d = core.DoubleClick()
        self.assertEqual([d.press(t, "left", 0.4, self.first) for t in (0.0, 0.1, 0.2, 0.3)],
                         [False, True, False, True])

    def test_reset_when_the_laser_leaves(self):
        d = core.DoubleClick()
        d.press(0.0, "left", 0.4, self.first)
        d.reset()
        self.assertFalse(d.press(0.1, "left", 0.4, self.first))

    def test_a_clock_that_went_back_is_no_double_click(self):
        d = core.DoubleClick()
        d.press(5.0, "left", 0.4, self.first)
        self.assertFalse(d.press(1.0, "left", 0.4, self.first))

    def test_slop_is_a_parameter(self):
        # 3 mm is 5 pixels: outside a held click's SLOP_PX (4), inside DOUBLE_PX (6)
        args = (self.cam, WIDE, WIDE.centre(), (3.0, -200.0, 0.0), (0, 1, 0), 200.0)
        self.assertFalse(core.within_slop(*args))
        self.assertTrue(core.within_slop(*args, slop_px=core.DOUBLE_PX))


class PressHolds(unittest.TestCase):
    """A press stays where it was pressed (a click, not yet a drag) judged by the HAND's own aim
    since the press, never by the drawn laser: the drawn laser has weight (vr_math.
    WeightedDirection) and may still be settling behind a hand that stopped dead and pressed
    (Luca: what you see is what you click; the coordinator, 2026-12-13: such a press must stay a
    click). The press itself lands where the drawn laser is (the frozen pixel)."""

    def setUp(self):
        self.vp = WIDE
        # the press's camera, made for the DRAWN laser, which lagged 5 degrees behind the hand
        self.drawn = yawed(-5.0)
        self.cam = core.camera_for("perspective", (0, -200, 0), self.drawn, 3.0, 5.0, 200.0, WIDE, WIDE.centre())
        self.pixel = WIDE.centre()
        self.start, self.hand = (0.0, -200.0, 0.0), yawed(0.0)  # the hand's own aim at the press

    def holds(self, origin, direction, held_s, on_handle=False, start=True):
        s, sd = (self.start, self.hand) if start else (None, None)
        return core.press_holds(self.cam, self.vp, self.pixel, s, sd, origin, direction, 6.0, 200.0, held_s,
                                on_handle)

    def test_a_still_hand_holds_the_press_while_the_drawn_laser_settles(self):
        # (the hand's ray is 5 degrees off the frozen pixel: the drawn laser was behind it)
        self.assertFalse(core.within_slop(self.cam, self.vp, self.pixel, self.start, self.hand, 200.0))
        self.assertTrue(self.holds(self.start, self.hand, 0.1))
        self.assertTrue(self.holds(self.start, self.hand, 1.0), "also held past CLICK_S (Select Other)")

    def test_the_trigger_pulls_jerk_is_forgiven_a_real_turn_is_a_drag(self):
        self.assertTrue(self.holds(self.start, yawed(1.2), 0.1))
        self.assertFalse(self.holds(self.start, yawed(3.0), 0.1), "the hand turned: a drag")
        self.assertFalse(self.holds((10.0, -200.0, 0.0), self.hand, 0.1), "the hand moved: a drag")

    def test_past_click_s_only_the_slop(self):
        self.assertFalse(self.holds(self.start, yawed(1.2), core.CLICK_S), "a slow drag after the press")
        self.assertTrue(self.holds((0.5, -200.0, 0.3), self.hand, core.CLICK_S), "within a few pixels")

    def test_a_press_that_grabbed_a_handle_is_a_drag_at_once(self):
        self.assertFalse(self.holds(self.start, yawed(1.0), 0.1, on_handle=True))
        self.assertTrue(self.holds(self.start, self.hand, 0.1, on_handle=True), "(not moved at all)")

    def test_no_aim_at_the_press_the_pixel_it_went_to(self):
        drawn_now = self.drawn
        self.assertTrue(self.holds(self.start, drawn_now, 0.1, start=False))
        self.assertFalse(self.holds(self.start, self.hand, 0.1, start=False))


class HandStill(unittest.TestCase):
    """The VR round 4 (the audit of 2026-12-14, item 2): a laser in a hand is shakier than a mouse
    on a desk. A second press whose hand's aim turned less than DOUBLE_CLICK_DEG (1 degree) and
    moved less than CLICK_PICKS pick reaches since the first is at the same spot for DoubleClick
    (vr_pointer.Pointer._double's near() asks hand_still when the drawn laser landed further than
    DOUBLE_PX); the timing is DoubleClick's (DoubleClicks above)."""

    AHEAD = (0.0, 1.0, 0.0)
    START = (0.0, -200.0, 0.0)

    def still(self, aim=AHEAD, origin=START):
        return core.hand_still((self.START, self.AHEAD), origin, aim, 6.0)

    def test_the_same_aim(self):
        self.assertTrue(self.still())

    def test_a_shaky_hand_still_double_clicks(self):
        self.assertTrue(self.still(aim=yawed(0.8)))
        self.assertFalse(self.still(aim=yawed(1.5)), "two quick clicks on neighbouring edges stay two clicks")
        self.assertFalse(self.still(origin=(10.0, -200.0, 0.0)), "the hand moved more than a pick reach")

    def test_no_first_press_or_no_aim(self):
        self.assertFalse(core.hand_still(None, self.START, self.AHEAD, 6.0))
        self.assertFalse(core.hand_still((None, None), self.START, self.AHEAD, 6.0))
        self.assertFalse(core.hand_still((self.START, self.AHEAD), None, None, 6.0))

    def test_with_double_click(self):
        """DoubleClick with a near() that asks hand_still: in time and still is a double click."""
        d = core.DoubleClick()
        first = (self.START, self.AHEAD)
        self.assertFalse(d.press(10.0, "left", 0.4, first))
        self.assertTrue(d.press(10.2, "left", 0.4, first,
                                lambda spot: core.hand_still(spot, self.START, yawed(0.8), 6.0)))
        d = core.DoubleClick()
        d.press(10.0, "left", 0.4, first)
        self.assertFalse(d.press(10.2, "left", 0.4, first,
                                 lambda spot: core.hand_still(spot, self.START, yawed(1.5), 6.0)))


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


def sample(t, degrees, origin=(0.0, 0.0, 0.0)):
    """A laser at time t turned `degrees` from +Y towards +X."""
    a = math.radians(degrees)
    return (t, origin, (math.sin(a), math.cos(a), 0.0), 1.0)


class RayMeetsBox(unittest.TestCase):
    BOX = (-10.0, -10.0, -110.0, 10.0, 10.0, -100.0)

    def test_reach(self):
        ray = ((0.0, 0.0, 0.0), (0.0, 0.0, -1.0))
        self.assertTrue(core.ray_meets_box(ray[0], ray[1], self.BOX))
        self.assertTrue(core.ray_meets_box(ray[0], ray[1], self.BOX, 105.0))
        self.assertFalse(core.ray_meets_box(ray[0], ray[1], self.BOX, 90.0))


class RestBeforeAPanel(unittest.TestCase):
    """The laser goes from the 3D view onto a VR panel (the number pad on the left hand): the
    view gets back where the laser rested before the quick move there, not where that move left
    it (Luca: the shape "follows the pointer while I use the pad"; FreeCAD's rectangle then went
    the other way)."""

    def test_rest_before_a_quick_sweep(self):
        trail = [sample(i / 72.0, 0.2 * (i % 2)) for i in range(10)]  # resting (a hand shakes)
        rest = trail[-1]
        trail += [sample((10 + i) / 72.0, 2.5 * (i + 1)) for i in range(18)]  # 180 degrees a second
        self.assertIs(core.rest_sample(trail), rest)

    def test_no_sweep_no_change(self):
        trail = [sample(i / 72.0, 0.1 * i) for i in range(20)]  # a slow drift (7 degrees a second)
        self.assertIs(core.rest_sample(trail), trail[-1])

    def test_a_short_trail(self):
        self.assertIsNone(core.rest_sample([]))
        only = sample(0.0, 0.0)
        self.assertIs(core.rest_sample([only]), only)

    def test_swept_all_along_the_trail(self):
        trail = [sample(i / 72.0, 3.0 * i) for i in range(30)]
        self.assertIs(core.rest_sample(trail), trail[0])  # (the oldest it knows)

    def test_a_stop_on_the_way_is_a_rest(self):
        trail = [sample(i / 72.0, 2.5 * i) for i in range(10)]
        trail += [sample((10 + i) / 72.0, 22.5) for i in range(10)]  # stopped there a moment
        stop = trail[-1]
        trail += [sample((20 + i) / 72.0, 22.5 + 2.5 * (i + 1)) for i in range(10)]
        self.assertIs(core.rest_sample(trail), stop)

    def test_the_hand_moving_counts_too(self):
        trail = [sample(i / 72.0, 0.0) for i in range(10)]
        rest = trail[-1]
        trail += [sample((10 + i) / 72.0, 0.0, (40.0 * (i + 1), 0.0, 0.0)) for i in range(10)]  # mm
        self.assertIs(core.rest_sample(trail, mm_per_m=1000.0), rest)


class PickReach(unittest.TestCase):
    def test_goes_by_the_distance(self):
        self.assertEqual(core.pick_reach(None, 0.006), 0.006)
        self.assertAlmostEqual(core.pick_reach(0.25, 0.006), 0.003)
        self.assertAlmostEqual(core.pick_reach(0.5, 0.006), 0.004)
        self.assertAlmostEqual(core.pick_reach(1.0, 0.006), 0.008)
        self.assertAlmostEqual(core.pick_reach(5.0, 0.006), 0.012)

    def test_a_still_laser_keeps_its_reach(self):
        self.assertEqual(core.pick_reach(0.6, 0.006), core.pick_reach(0.602, 0.006))


if __name__ == "__main__":
    unittest.main()
