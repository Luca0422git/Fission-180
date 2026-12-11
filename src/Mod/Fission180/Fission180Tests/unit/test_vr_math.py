# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR port's maths (fission180/vr_math.py): rotations, poses, rays against panels, the world
(the design placed in the room) and moving / zooming it with the grips. Runs without FreeCAD."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_math as m  # noqa: E402

QUARTER_UP = m.axis_angle((0, 1, 0), math.pi / 2)


def near(a, b, tol=1e-6):
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(abs(x - y) < tol for x, y in zip(a, b))
    return abs(a - b) < tol


class Rotations(unittest.TestCase):
    def test_quarter_turn_about_up(self):
        self.assertTrue(near(m.qrot(QUARTER_UP, (1, 0, 0)), (0, 0, -1)))

    def test_between(self):
        self.assertTrue(near(m.qrot(m.between((1, 0, 0), (0, 0, 2)), (1, 0, 0)), (0, 0, 1)))
        self.assertTrue(near(m.qrot(m.between((1, 0, 0), (-1, 0, 0)), (1, 0, 0)), (-1, 0, 0)))
        self.assertTrue(near(m.between((0, 1, 0), (0, 3, 0)), (0, 0, 0, 1)))

    def test_qmul_and_conjugate(self):
        q = m.qmul(QUARTER_UP, m.qconj(QUARTER_UP))
        self.assertTrue(near(q, (0, 0, 0, 1)))

    def test_forward_is_minus_z(self):
        self.assertTrue(near(m.forward((0, 0, 0, 1)), (0, 0, -1)))
        self.assertTrue(near(m.forward(QUARTER_UP), (-1, 0, 0)))


class Poses(unittest.TestCase):
    def test_pose_from7(self):
        p = m.pose_from7((1, 2, 3, 0, 0, 0, 1))
        self.assertEqual(p, ((1.0, 2.0, 3.0), (0.0, 0.0, 0.0, 1.0)))
        self.assertIsNone(m.pose_from7(None))

    def test_apply_and_inverse(self):
        p = ((1, 2, 3), QUARTER_UP)
        point = m.pose_apply(p, (1, 0, 0))
        self.assertTrue(near(point, (1, 2, 2)))
        back = m.pose_apply(m.pose_inverse(p), point)
        self.assertTrue(near(back, (1, 0, 0)))

    def test_mul_is_apply_twice(self):
        a = ((1, 0, 0), QUARTER_UP)
        b = ((0, 1, 0), m.axis_angle((1, 0, 0), 0.3))
        v = (0.2, -0.4, 0.7)
        self.assertTrue(near(m.pose_apply(m.pose_mul(a, b), v), m.pose_apply(a, m.pose_apply(b, v))))


class Rays(unittest.TestCase):
    def test_ray_plane(self):
        self.assertTrue(near(m.ray_plane((0, 0, 0), (0, 0, -1), (0, 0, -2), (0, 0, 1)), 2.0))
        self.assertIsNone(m.ray_plane((0, 0, 0), (0, 0, 1), (0, 0, -2), (0, 0, 1)), "behind the ray")
        self.assertIsNone(m.ray_plane((0, 0, 0), (1, 0, 0), (0, 0, -2), (0, 0, 1)), "parallel")

    def test_ray_quad_corners(self):
        quad = ((0, 1, -1), (0, 0, 0, 1))  # 0.4 x 0.2 m, facing +Z (towards the viewer at the origin)
        hit = m.ray_quad((0, 1, 0), (0, 0, -1), quad, 0.4, 0.2)
        self.assertTrue(near(hit, (1.0, 0.5, 0.5)))
        top_left = m.ray_quad((-0.19, 1.09, 0), (0, 0, -1), quad, 0.4, 0.2)
        self.assertTrue(near(top_left[1:], (0.025, 0.05)))
        self.assertIsNone(m.ray_quad((0.3, 1, 0), (0, 0, -1), quad, 0.4, 0.2), "beside the quad")

    def test_billboard_faces_head_upright(self):
        q = m.billboard((0, 1, -1), (0, 1.5, 0))
        to_head = m.normalized(m.sub((0, 1.5, 0), (0, 1, -1)))
        self.assertTrue(near(m.qrot(q, (0, 0, 1)), to_head))
        self.assertAlmostEqual(m.qrot(q, (1, 0, 0))[1], 0.0, places=6)  # no roll: its x stays level


class World(unittest.TestCase):
    def test_true_size_millimetres_to_metres(self):
        w = m.World()
        w.position = (0, 1, -0.5)
        a, b = w.to_room((0, 0, 0)), w.to_room((100, 0, 0))
        self.assertTrue(near(m.length(m.sub(b, a)), 0.1))  # 100 mm is 10 cm in the room

    def test_cad_up_is_room_up_and_y_goes_away(self):
        w = m.World()
        self.assertTrue(near(w.to_room((0, 0, 1000)), (0, 1, 0)))
        self.assertTrue(near(w.to_room((0, 1000, 0)), (0, 0, -1)))

    def test_centre_and_round_trip(self):
        w = m.World()
        w.centre_mm = (50, 20, 10)
        w.position = (0.3, 1.1, -0.6)
        w.orientation = QUARTER_UP
        w.scale = 2.5
        self.assertTrue(near(w.to_room((50, 20, 10)), (0.3, 1.1, -0.6)))
        p = (12, -40, 77)
        self.assertTrue(near(w.to_design(w.to_room(p)), p, 1e-6))
        d = m.normalized((0.2, -1, 0.4))
        self.assertTrue(near(w.dir_to_room(w.dir_to_design(d)), d))
        self.assertTrue(near(m.length(w.dir_to_design(d)), 1.0))
        self.assertTrue(near(w.mm_per_m(), 400.0))


def holding(x, y, z, q=(0, 0, 0, 1)):
    return (True, ((x, y, z), q))


def open_hand(x=0, y=0, z=0):
    return (False, ((x, y, z), (0, 0, 0, 1)))


class Grab(unittest.TestCase):
    def setUp(self):
        self.w = m.World()
        self.w.position = (0, 1.2, -0.5)
        self.g = m.WorldGrab(self.w)

    def test_open_hands_move_nothing(self):
        self.g.update([open_hand(), open_hand(0.3)])
        self.assertTrue(near(self.w.position, (0, 1.2, -0.5)))
        self.assertEqual(self.w.scale, 1.0)

    def test_one_hand_glued(self):
        hands = [open_hand(), holding(0.1, 1.2, -0.4)]
        self.g.update(hands)
        self.assertTrue(near(self.w.position, (0, 1.2, -0.5)), "no jump when grabbing")
        hands[1] = holding(0.3, 1.0, -0.4)
        self.g.update(hands)
        self.assertTrue(near(self.w.position, (0.2, 1.0, -0.5)))
        hands[1] = holding(0.3, 1.0, -0.4, QUARTER_UP)
        self.g.update(hands)
        self.assertTrue(near(self.w.position, (0.2, 1.0, -0.3)))
        self.assertEqual(self.w.scale, 1.0)
        hands[1] = (False, ((5, 5, 5), (0, 0, 0, 1)))
        self.g.update(hands)
        self.assertTrue(near(self.w.position, (0.2, 1.0, -0.3)), "letting go leaves it")

    def test_two_hands_scale_about_middle_and_snap(self):
        hands = [holding(-0.1, 1.2, -0.5), holding(0.1, 1.2, -0.5)]
        self.g.update(hands)
        hands = [holding(-0.3, 1.2, -0.5), holding(0.3, 1.2, -0.5)]
        self.g.update(hands)
        self.assertTrue(near(self.w.scale, 3.0))
        self.assertTrue(near(self.w.position, (0, 1.2, -0.5)))
        self.assertFalse(self.g.snapped)
        hands = [holding(-0.104, 1.2, -0.5), holding(0.104, 1.2, -0.5)]
        self.g.update(hands)
        self.assertEqual(self.w.scale, 1.0, "exactly true size")
        self.assertTrue(self.g.snapped, "it just snapped: a buzz")
        self.g.update(hands)
        self.assertFalse(self.g.snapped, "only the update that snaps says so")
        hands = [holding(-0.0001, 1.2, -0.5), holding(0.0001, 1.2, -0.5)]
        self.g.update(hands)
        self.assertGreaterEqual(self.w.scale, m.WorldGrab.MIN_SCALE)

    def test_two_hands_turn(self):
        self.w.position = (0, 1, 0)
        self.g.update([holding(-0.1, 1, 0), holding(0.1, 1, 0)])
        self.g.update([holding(0, 1, 0.1), holding(0, 1, -0.1)])
        self.assertTrue(near(m.qrot(self.w.orientation, (1, 0, 0)), (0, 0, -1), 1e-9))
        self.assertEqual(self.w.scale, 1.0)

    def test_two_to_one_no_jump(self):
        self.w.position = (0, 1, 0)
        self.g.update([holding(-0.1, 1, 0), holding(0.1, 1, 0)])
        self.g.update([holding(-0.2, 1, 0), holding(0.2, 1, 0)])
        before, scale = self.w.position, self.w.scale
        self.g.update([open_hand(-0.2, 1, 0), holding(0.2, 1, 0)])
        self.assertTrue(near(self.w.position, before))
        self.assertEqual(self.w.scale, scale)

    def test_snap(self):
        self.assertEqual(m.WorldGrab.snap(1.04), 1.0)
        self.assertEqual(m.WorldGrab.snap(0.95), 1.0)
        self.assertEqual(m.WorldGrab.snap(1.2), 1.2)

    def test_zoom_about_point(self):
        p = (0.1, 1.0, -0.4)
        design_point = self.w.to_design(p)
        m.zoom_about(self.w, p, 2.0)
        self.assertTrue(near(self.w.scale, 2.0))
        self.assertTrue(near(self.w.to_room(design_point), p), "the point under the laser stays put")
        m.zoom_about(self.w, p, 0.51)  # 2.0 * 0.51 = 1.02: snaps
        self.assertEqual(self.w.scale, 1.0)


class PlaceInFront(unittest.TestCase):
    def test_true_size_in_front_level(self):
        w = m.World()
        w.scale = 3.0
        head = ((0, 1.6, 0), m.axis_angle((0, 1, 0), 0.0))
        m.place_in_front(w, head, 100.0)
        self.assertEqual(w.scale, 1.0)
        self.assertTrue(near(w.position, (0, 1.45, -0.4)))
        self.assertTrue(near(m.qrot(w.orientation, (0, 1, 0)), (0, 1, 0)), "never tilted")

    def test_looking_down_still_level(self):
        w = m.World()
        head = ((0, 1.6, 0), m.axis_angle((1, 0, 0), -1.2))
        m.place_in_front(w, head, 100.0)
        self.assertTrue(near(m.qrot(w.orientation, (0, 1, 0)), (0, 1, 0)))
        self.assertLess(w.position[2], -0.3)

    def test_floor(self):
        self.assertEqual(m.floor_height("headset", ((0, 1.7, 0), (0, 0, 0, 1))), 0.0)
        self.assertTrue(near(m.floor_height("guess", ((0, 0.2, 0), (0, 0, 0, 1))), -1.3))


if __name__ == "__main__":
    unittest.main()
