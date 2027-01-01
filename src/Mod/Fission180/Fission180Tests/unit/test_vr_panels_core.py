# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's flat panels (fission180/vr_panels_core.py): where the laser meets a panel, which panel
gets it, a press that stays with the panel it started on, the thumbstick as a mouse wheel, double
clicks, and where floating panels go. Runs without FreeCAD."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_math as m  # noqa: E402
from fission180 import vr_panels_core as core  # noqa: E402

FACING_US = ((0.0, 1.5, -1.0), (0.0, 0.0, 0.0, 1.0))  # a panel 1 m ahead, facing +Z (us)


def near(a, b, tol=1e-6):
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(near(x, y, tol) for x, y in zip(a, b))
    return abs(a - b) < tol


class PlaneHit(unittest.TestCase):
    def test_centre(self):
        hit = core.plane_hit((0, 1.5, 0), (0, 0, -1), FACING_US, 0.4, 0.2)
        self.assertTrue(near(hit, (1.0, 0.5, 0.5)))

    def test_top_left_is_zero(self):
        hit = core.plane_hit((-0.2, 1.6, 0), (0, 0, -1), FACING_US, 0.4, 0.2)
        self.assertTrue(near(hit[1:], (0.0, 0.0)))

    def test_outside_is_not_clamped(self):
        hit = core.plane_hit((0.4, 1.5, 0), (0, 0, -1), FACING_US, 0.4, 0.2)
        self.assertTrue(near(hit[1], 1.5))
        self.assertFalse(core.inside(hit[1], hit[2]))

    def test_behind_or_parallel(self):
        self.assertIsNone(core.plane_hit((0, 1.5, 0), (0, 0, 1), FACING_US, 0.4, 0.2))
        self.assertIsNone(core.plane_hit((0, 1.5, 0), (1, 0, 0), FACING_US, 0.4, 0.2))

    def test_aim_ray_hits_the_spot(self):
        pose = ((0.3, 1.2, -0.7), m.axis_angle((0.3, 1, 0.2), 0.8))
        origin, direction = core.aim_ray(pose, 0.3, 0.2, 0.25, 0.75)
        hit = core.plane_hit(origin, direction, pose, 0.3, 0.2)
        self.assertTrue(near(hit, (core.AIM_BACK, 0.25, 0.75)))

    def test_pixels(self):
        self.assertEqual(core.pixels(0.25, 0.5, 400, 100), (100.0, 50.0))
        self.assertEqual(core.region_pixel(0.5, 0.5, (10, 20, 100, 40)), (60.0, 40.0))


class Nearest(unittest.TestCase):
    def test_nearest_wins(self):
        self.assertEqual(core.nearest([("a", 1.0, 0.5, 0.5), ("b", 0.4, 0.1, 0.1)])[0], "b")

    def test_none(self):
        self.assertIsNone(core.nearest([]))


def frame(router, hit=None, left=False, right=False, project=None, blocked=False):
    return router.frame(hit, {"left": left, "right": right}, project or (lambda key: None), blocked)


class Router(unittest.TestCase):
    def test_hover_then_leave(self):
        r = core.Router()
        events, claim = frame(r, ("a", 10, 20, 0.5))
        self.assertEqual(events, [("hover", "a", 10, 20)])
        self.assertEqual(claim, 0.5)
        events, claim = frame(r, None)
        self.assertEqual(events, [("leave", "a")])
        self.assertIsNone(claim)

    def test_moving_to_another_panel(self):
        r = core.Router()
        frame(r, ("a", 1, 1, 0.5))
        events, _ = frame(r, ("b", 2, 2, 0.6))
        self.assertEqual(events, [("leave", "a"), ("hover", "b", 2, 2)])

    def test_click(self):
        r = core.Router()
        frame(r, ("a", 1, 1, 0.5))
        events, claim = frame(r, ("a", 1, 1, 0.5), left=True)
        self.assertEqual(events[-1], ("press", "a", "left", 1, 1))
        self.assertEqual(claim, 0.5)
        events, claim = frame(r, ("a", 1, 1, 0.5))
        self.assertEqual(events[-1], ("release", "a", "left", 1, 1))
        self.assertEqual(claim, 0.5)

    def test_press_released_on_the_same_panel(self):
        """Review focus 1: the laser moved off (onto panel b, then nowhere): the release still
        goes to a, at the spot on a's plane, and the laser stays claimed meanwhile."""
        r = core.Router()
        frame(r, ("a", 1, 1, 0.5))
        frame(r, ("a", 1, 1, 0.5), left=True)
        spot = {"a": (500, 30, 0.7)}
        events, claim = frame(r, ("b", 5, 5, 0.4), left=True, project=spot.get)
        self.assertEqual(events, [("hover", "a", 500, 30)])
        self.assertEqual(claim, 0.7)
        events, claim = frame(r, None, left=False, project=lambda key: None)
        self.assertEqual(events, [("hover", "a", 500, 30), ("release", "a", "left", 500, 30)])
        self.assertIsNotNone(claim)
        events, claim = frame(r, ("b", 5, 5, 0.4))
        self.assertEqual(events, [("leave", "a"), ("hover", "b", 5, 5)])

    def test_press_outside_is_never_a_panels(self):
        """A press in the 3D scene, then the laser over a panel: the panel neither claims nor
        gets the release (the 3D view keeps its own press)."""
        r = core.Router()
        events, claim = frame(r, None, left=True)
        self.assertEqual(events, [])
        events, claim = frame(r, ("a", 1, 1, 0.5), left=True)
        self.assertEqual(events, [])
        self.assertIsNone(claim)
        events, claim = frame(r, ("a", 1, 1, 0.5), left=False)
        self.assertEqual(events, [])
        self.assertIsNone(claim)
        events, claim = frame(r, ("a", 1, 1, 0.5))
        self.assertEqual(events, [("hover", "a", 1, 1)])
        self.assertEqual(claim, 0.5)

    def test_right_button(self):
        r = core.Router()
        frame(r, ("a", 3, 4, 0.5))
        events, _ = frame(r, ("a", 3, 4, 0.5), right=True)
        self.assertEqual(events[-1], ("press", "a", "right", 3, 4))
        events, _ = frame(r, ("a", 3, 4, 0.5))
        self.assertEqual(events[-1], ("release", "a", "right", 3, 4))

    def test_blocked_by_another_layer(self):
        r = core.Router()
        events, claim = frame(r, ("a", 1, 1, 0.5), left=True, blocked=True)
        self.assertEqual(events, [])
        self.assertIsNone(claim)

    def test_release_all(self):
        r = core.Router()
        frame(r, ("a", 1, 1, 0.5))
        frame(r, ("a", 2, 2, 0.5), left=True)
        self.assertEqual(r.release_all(), [("release", "a", "left", 2, 2), ("leave", "a")])
        self.assertIsNone(r.owner())
        self.assertEqual(r.release_all(), [])

    def test_forget(self):
        r = core.Router()
        frame(r, ("a", 1, 1, 0.5))
        frame(r, ("a", 1, 1, 0.5), left=True)
        r.forget("a")
        self.assertIsNone(r.owner())
        events, claim = frame(r, None)
        self.assertEqual(events, [])


class Wheel(unittest.TestCase):
    def test_steps_while_pushed(self):
        w = core.WheelStepper()
        self.assertEqual(w.update(0.3, 0.0), 0)
        self.assertEqual(w.update(0.9, 1.0), 1)
        self.assertEqual(w.update(0.9, 1.1), 0)
        self.assertEqual(w.update(0.9, 1.16), 1)
        self.assertEqual(w.update(0.9, 1.2), 0)
        self.assertEqual(w.update(0.9, 1.31), 1)
        self.assertEqual(w.update(0.1, 1.4), 0)
        self.assertEqual(w.update(-0.8, 1.41), -1)

    def test_reset(self):
        w = core.WheelStepper()
        w.update(0.9, 1.0)
        w.reset()
        self.assertEqual(w.update(0.9, 1.01), 1)


class DoubleClick(unittest.TestCase):
    def test_two_quick_presses(self):
        c = core.Clicks()
        self.assertFalse(c.press(1.0, "a", "left", 10, 10, 0.4))
        self.assertTrue(c.press(1.2, "a", "left", 12, 11, 0.4))
        self.assertFalse(c.press(1.3, "a", "left", 12, 11, 0.4))  # (a third starts again)

    def test_too_slow_or_moved(self):
        c = core.Clicks()
        c.press(1.0, "a", "left", 10, 10, 0.4)
        self.assertFalse(c.press(1.5, "a", "left", 10, 10, 0.4))
        self.assertFalse(c.press(1.6, "a", "left", 40, 10, 0.4))
        self.assertFalse(c.press(1.7, "b", "left", 40, 10, 0.4))

    def test_a_trigger_pull_jerks_the_laser(self):
        """VR, 2026-12-14 (Home's tiles, the browser's sketches open with a double-click): a
        trigger pulled with the whole hand moves the laser a little; within DOUBLE_SLOP_M on the
        panel two pulls are still a double click, delivered where the first one was."""
        c = core.Clicks()
        slop = core.double_slop(1800, 1.3)  # (a 1800 px page shown 1.3 m wide)
        self.assertTrue(near(slop, core.DOUBLE_SLOP_M * 1800 / 1.3))
        self.assertGreater(slop, core.Clicks.SLOP)
        self.assertFalse(c.press(1.0, "a", "left", 100, 100, 0.4, slop))
        self.assertEqual(c.at, (100, 100))
        self.assertTrue(c.press(1.2, "a", "left", 100 + slop * 0.7, 100 - slop * 0.5, 0.4, slop))
        self.assertEqual(c.at, (100, 100))  # (the second press lands on the first one's spot)
        self.assertFalse(c.press(2.0, "a", "left", 100, 100, 0.4, slop))
        self.assertFalse(c.press(2.1, "a", "left", 100 + slop * 1.5, 100, 0.4, slop))
        self.assertEqual(c.at, (100 + slop * 1.5, 100))

    def test_the_slop_is_never_less_than_six_pixels(self):
        c = core.Clicks()
        c.press(1.0, "a", "left", 10, 10, 0.4, 1.0)
        self.assertTrue(c.press(1.1, "a", "left", 15, 10, 0.4, 1.0))
        self.assertGreater(core.double_slop(10, 1.0), 0.0)
        self.assertEqual(core.double_slop(0, 0.0), core.Clicks.SLOP)


_S = math.sqrt(0.5)
# the Y palette's plane on the left controller (vr_menus_core.DEFAULT_FRAME)
FRAME = ((0.0, 0.03, 0.0), m.from_axes((1.0, 0.0, 0.0), (0.0, _S, -_S), (0.0, _S, _S)))
GRIP = ((-0.2, 1.1, -0.4), m.axis_angle((0.2, 1.0, 0.1), 0.7))  # the left controller, turned


def plane_point(pose, x, y):
    """A point of a panel (its own x, y in metres from its middle) in the palette's plane."""
    return m.pose_apply(m.pose_inverse(FRAME), m.pose_apply(pose, (x, y, 0.0)))


class HeldStill(unittest.TestCase):
    """core.held_still: a trigger pull's jerk on a drawing or a schematic is a click, not a drag."""

    def test_when(self):
        self.assertTrue(core.held_still(0.0, 9.0, 11.5))
        self.assertTrue(core.held_still(10.0, 0.1, 11.5))
        self.assertFalse(core.held_still(10.0, 0.5, 11.5))  # (held on: a slow drag)
        self.assertFalse(core.held_still(15.0, 0.1, 11.5))  # (further: a quick one)
        self.assertTrue(core.held_still(2.0, 5.0, 11.5))


class Placement(unittest.TestCase):
    """Luca: "I would like them to be connected to my left controller. If we could align that box
    to the left side of the left controller ... I want all the dialog boxes and options to be
    anchored to the left controller ... I don't want it to follow my gaze"."""

    def test_reading_frame_is_the_palettes(self):
        self.assertTrue(near(core.READ_FRAME[0], FRAME[0]))
        self.assertTrue(near(core.READ_FRAME[1], FRAME[1]))

    def test_a_dialog_left_of_the_controller(self):
        (pose,) = core.left_stack([(0.25, 0.2)], FRAME)
        right = plane_point(pose, 0.125, 0.0)
        left = plane_point(pose, -0.125, 0.0)
        self.assertTrue(near(right[0], -core.LEFT_GAP))  # its right edge LEFT_GAP left of it
        self.assertLess(left[0], right[0])
        top = plane_point(pose, 0.125, 0.1)
        self.assertTrue(near(top[1], core.LEFT_TOP))  # its top edge LEFT_TOP up the plane
        self.assertTrue(near(right[2], 0.0))  # its right edge in the palette's plane

    def test_tilted_for_reading_turned_towards_the_body(self):
        (pose,) = core.left_stack([(0.25, 0.2)], FRAME)
        front = m.qrot(m.qconj(FRAME[1]), m.qrot(pose[1], (0.0, 0.0, 1.0)))  # in the plane's axes
        self.assertTrue(near(front, (math.sin(core.LEFT_TURN), 0.0, math.cos(core.LEFT_TURN))))
        up = m.qrot(m.qconj(FRAME[1]), m.qrot(pose[1], (0.0, 1.0, 0.0)))
        self.assertTrue(near(up, (0.0, 1.0, 0.0)))  # upright in the plane (no roll)

    def test_static_to_the_controller(self):
        """The poses are in the controller's own space and know nothing of the head: turning the
        head (or the controller) never turns them."""
        a = core.left_stack([(0.25, 0.2), (0.2, 0.1)], FRAME)
        b = core.left_stack([(0.25, 0.2), (0.2, 0.1)], FRAME)
        self.assertEqual(a, b)
        room = m.pose_mul(GRIP, a[0])
        self.assertTrue(near(m.pose_mul(m.pose_inverse(GRIP), room)[0], a[0][0]))

    def test_several_side_by_side_without_overlapping(self):
        sizes = [(0.25, 0.3), (0.18, 0.08), (0.3, 0.12)]
        poses = core.left_stack(sizes, FRAME)
        for (pose, (w, _h)), (other, (w2, _h2)) in zip(zip(poses, sizes), zip(poses[1:], sizes[1:])):
            left_edge = plane_point(pose, -w / 2.0, 0.0)[0]
            next_right = plane_point(other, w2 / 2.0, 0.0)[0]
            self.assertGreaterEqual(left_edge - next_right, core.LEFT_STACK_GAP - 1e-9)
        tops = [plane_point(p, 0.0, h / 2.0)[1] for p, (_w, h) in zip(poses, sizes)]
        self.assertTrue(all(near(top, core.LEFT_TOP) for top in tops))  # their tops in a line

    def test_tall_dialog_is_scaled_to_the_maximum_height(self):
        self.assertEqual(core.fit_density(400, 1800.0, core.DIALOG_MAX_H), 1800.0)
        density = core.fit_density(1200, 1800.0, core.DIALOG_MAX_H)
        self.assertTrue(near(1200 / density, core.DIALOG_MAX_H))
        self.assertGreater(core.DIALOG_MAX_H, 0.2)
        self.assertLess(core.DIALOG_MAX_H, 0.4)

    def test_on_anchor(self):
        anchor = ((0.0, 1.0, -1.0), (0.0, 0.0, 0.0, 1.0))
        # a 100 x 50 px popup whose top-left is 200, 100 px from a 400 x 300 px panel's
        # top-left, at 1000 px / m: its middle 0.25 m from the left, 0.125 m from the top
        pose = core.on_anchor(anchor, (400, 300), 1000.0, (200, 100), (100, 50), lift=0.01)
        self.assertTrue(near(pose[0], (0.05, 1.025, -0.99)))


class XPanel(unittest.TestCase):
    def test_sizes_keep_the_browser_readable(self):
        timeline, browser = core.x_sizes((1600, 40), (300, 500))
        self.assertTrue(near(browser, (0.15, 0.25)))  # 2000 px / m
        self.assertTrue(near(timeline[0], core.X_WIDTH))
        self.assertTrue(near(timeline[1], 40 * core.X_WIDTH / 1600))

    def test_short_timeline_is_not_stretched(self):
        timeline, _browser = core.x_sizes((300, 40), (300, 500))
        self.assertTrue(near(timeline, (0.15, 0.02)))

    def test_tall_browser_is_shrunk(self):
        _timeline, browser = core.x_sizes((300, 40), (300, 1400))
        self.assertTrue(near(browser[1], core.BROWSER_MAX_H))

    def test_the_animation_timeline_has_a_size_of_its_own(self):
        """Its bars, buttons and tabs are smaller than a browser's row: 640 pixels across the whole
        width there is, whatever the browser under it has."""
        for browser_px in ((300, 500), (300, 1400)):
            timeline, browser = core.x_sizes((640, 168), browser_px, core.ANIMATION_PX_PER_M)
            self.assertTrue(near(timeline, (0.4, 0.105)), timeline)
            self.assertEqual(browser, core.x_sizes((640, 40), browser_px)[1])
        self.assertTrue(core.x_sizes((1800, 168), (300, 500), core.ANIMATION_PX_PER_M)[0][0] <= core.X_WIDTH)

    def test_layout_is_an_l(self):
        corner = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))
        tl, br = core.x_layout(corner, (0.4, 0.02), (0.15, 0.25))
        self.assertTrue(near(tl[0], (0.2, -0.01, 0.0)))
        self.assertTrue(near(br[0], (0.075, -0.02 - core.X_GAP - 0.125, 0.0)))

    def test_frame_is_static_right_of_and_above_the_hand(self):
        """The X panel stays on the left controller's right (Luca's sketch 1), in the palette's
        plane, never turned to face the head."""
        corner = core.x_frame(0.3, FRAME)
        local = m.pose_mul(m.pose_inverse(FRAME), corner)
        self.assertTrue(near(local[0], (core.X_RIGHT, core.X_ABOVE + 0.3, 0.0)))
        self.assertTrue(near(local[1], (0.0, 0.0, 0.0, 1.0)))


class Seen(unittest.TestCase):
    """The laser stops only at what is seen of a panel."""

    @staticmethod
    def half(u, _v):  # (the left half painted, the right half see-through)
        return 255 if u < 0.5 else 0

    def test_the_painted_part(self):
        self.assertTrue(core.seen_near(self.half, 0.2, 0.5, 0.2, 0.2))

    def test_the_see_through_part(self):
        self.assertFalse(core.seen_near(self.half, 0.9, 0.5, 0.2, 0.2))

    def test_a_few_millimetres_beside_it(self):
        self.assertTrue(core.seen_near(self.half, 0.52, 0.5, 0.2, 0.2))  # (4 mm)

    def test_nothing_painted(self):
        self.assertFalse(core.seen_near(lambda _u, _v: 0, 0.5, 0.5, 0.2, 0.3))


class Tiles(unittest.TestCase):
    def test_small_stays_whole(self):
        self.assertEqual(core.tiles(280, 200, 288), [None])
        self.assertEqual(core.tiles(5000, 200, None), [None])

    def test_they_cover_it_once(self):
        for width, height, side in ((560, 1120, 288), (360, 720, 288), (289, 100, 288), (1000, 7, 200)):
            cut = core.tiles(width, height, side)
            self.assertEqual(sum((r - l) * (b - t) for l, t, r, b in cut), width * height)
            self.assertEqual((min(c[0] for c in cut), min(c[1] for c in cut)), (0, 0))
            self.assertEqual((max(c[2] for c in cut), max(c[3] for c in cut)), (width, height))
            for l, t, r, b in cut:
                self.assertTrue(0 < r - l <= side * 1.25 + 1 and 0 < b - t <= side * 1.25 + 1, (l, t, r, b))


class PictureFirst(unittest.TestCase):
    def pictures(self, times):
        """Whether each picture that begins at these times (and ends a little later) draws panels."""
        one, out = core.PictureFirst(), []
        for now in times:
            out.append(not one.put_off(now))
            one.ended(now + 0.005)
        return out

    def test_the_picture_after_a_long_work_comes_first(self):
        self.assertEqual(self.pictures([0.0, 0.014, 0.028, 0.5, 0.514, 0.528]), [True, True, True, False, True, True])

    def test_never_twice_running(self):
        self.assertEqual(self.pictures([0.0, 1.0, 2.0, 3.0, 4.0]), [True, False, True, False, True])


class Typing(unittest.TestCase):
    def test_note(self):
        self.assertTrue(core.needs_typed_name("save_file"))
        self.assertTrue(core.needs_typed_name("text_input"))
        self.assertFalse(core.needs_typed_name("open_file"))
        self.assertFalse(core.needs_typed_name("message"))


if __name__ == "__main__":
    unittest.main()
