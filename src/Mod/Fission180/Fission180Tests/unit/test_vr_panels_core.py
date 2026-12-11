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
HEAD = ((0.0, 1.6, 0.0), (0.0, 0.0, 0.0, 1.0))  # looking along -Z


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


class Placement(unittest.TestCase):
    def facing(self, pose, head):
        """The panel's front (+Z) points at the head, and its x axis is level."""
        to_head = m.normalized(m.sub(head, pose[0]))
        front = m.qrot(pose[1], (0, 0, 1))
        return near(front, to_head, 1e-6) and abs(m.qrot(pose[1], (1, 0, 0))[1]) < 1e-9

    def test_beside_gaze_is_right_and_ahead(self):
        pose = core.beside_gaze(HEAD)
        self.assertGreater(pose[0][0], 0.1)  # right
        self.assertLess(pose[0][2], -0.3)  # ahead
        self.assertTrue(self.facing(pose, HEAD[0]))

    def test_beside_gaze_turns_with_the_head(self):
        turned = (HEAD[0], m.axis_angle((0, 1, 0), math.pi / 2))  # looking along -X
        pose = core.beside_gaze(turned)
        self.assertLess(pose[0][0], -0.3)  # ahead is -X now
        self.assertLess(pose[0][2], -0.1)  # right is -Z

    def test_stacking(self):
        a, b = core.beside_gaze(HEAD, 0), core.beside_gaze(HEAD, 1)
        self.assertGreater(m.length(m.sub(a[0], b[0])), 0.03)

    def test_in_front(self):
        pose = core.in_front(HEAD)
        self.assertTrue(near(pose[0][0], 0.0))
        self.assertLess(pose[0][2], -0.3)
        self.assertTrue(self.facing(pose, HEAD[0]))

    def test_at_point_comes_towards_the_head(self):
        point = (0.2, 1.4, -0.8)
        pose = core.at_point(point, HEAD[0], toward=0.05)
        self.assertTrue(near(m.length(m.sub(pose[0], point)), 0.05))
        self.assertLess(m.length(m.sub(pose[0], HEAD[0])), m.length(m.sub(point, HEAD[0])))

    def test_beside_point(self):
        point = (0.0, 1.4, -0.8)
        pose = core.beside_point(point, HEAD[0], 0.14, 0.2)
        right = m.qrot(pose[1], (1, 0, 0))
        offset = m.sub(pose[0], point)
        self.assertGreater(m.dot(offset, right), 0.07)  # its left edge is right of the point
        self.assertTrue(self.facing(pose, HEAD[0]))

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

    def test_layout_is_an_l(self):
        corner = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))
        tl, br = core.x_layout(corner, (0.4, 0.02), (0.15, 0.25))
        self.assertTrue(near(tl[0], (0.2, -0.01, 0.0)))
        self.assertTrue(near(br[0], (0.075, -0.02 - core.X_GAP - 0.125, 0.0)))

    def test_frame_faces_the_head_and_sits_above_right_of_the_hand(self):
        grip = ((-0.2, 1.1, -0.4), m.axis_angle((1, 0, 0), -0.6))
        local = core.x_frame(grip, HEAD, 0.3)
        room = m.pose_mul(grip, local)
        self.assertGreater(room[0][0], grip[0][0])  # right of the hand
        self.assertGreater(room[0][1], grip[0][1] + 0.25)  # its top above the hand
        front = m.qrot(room[1], (0, 0, 1))
        self.assertGreater(m.dot(front, m.normalized(m.sub(HEAD[0], room[0]))), 0.8)


class Typing(unittest.TestCase):
    def test_note(self):
        self.assertTrue(core.needs_typed_name("save_file"))
        self.assertTrue(core.needs_typed_name("text_input"))
        self.assertFalse(core.needs_typed_name("open_file"))
        self.assertFalse(core.needs_typed_name("message"))


if __name__ == "__main__":
    unittest.main()
