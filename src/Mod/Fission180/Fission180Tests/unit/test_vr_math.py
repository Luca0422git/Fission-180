# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR port's maths (fission180/vr_math.py): rotations, poses, rays against panels, the world
(the design placed in the room) and moving / zooming it with the grips. Runs without FreeCAD."""

import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from Fission180Tests.gui import vr_shake  # noqa: E402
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


# -- weight (Luca, 2026-12-13: "the workspace should lag behind the movement of the controller.
# Same thing with the pointer. The pointer should have weight to it") ------------------------------
RATES = (72.0, 90.0, 120.0)  # the headsets' frame rates
WEIGHT = 0.14  # seconds (the tests' own weight; vr_settings_core's levels are tested there)


def angle(a, b):
    return math.acos(max(-1.0, min(1.0, m.dot(m.normalized(a), m.normalized(b)))))


class FollowPart(unittest.TestCase):
    def test_no_weight_all_at_once_no_time_nothing(self):
        self.assertEqual(m.follow_part(1 / 90.0, 0.0), 1.0)
        self.assertEqual(m.follow_part(0.0, WEIGHT), 0.0)

    def test_a_weight_closes_the_gap_as_exp(self):
        self.assertTrue(near(m.follow_part(WEIGHT, WEIGHT), 1.0 - math.exp(-1.0), 1e-12))

    def test_frames_add_up_to_the_same_time(self):
        """Two short frames leave as much of the gap as one long one: the same in time at any
        frame rate."""
        a, b = 1 / 72.0, 1 / 120.0
        left = (1.0 - m.follow_part(a, WEIGHT)) * (1.0 - m.follow_part(b, WEIGHT))
        self.assertTrue(near(left, 1.0 - m.follow_part(a + b, WEIGHT), 1e-12))


def turn_laser(hz, seconds, weight=WEIGHT, turn=math.radians(30.0), start=(0.0, 0.0, -1.0)):
    """A laser pointing along `start` whose aim turns `turn` about Y at once and is then held:
    the laser's direction after `seconds`, and every direction on the way."""
    laser = m.WeightedDirection()
    laser.update(start, 0.0, weight)
    target = m.qrot(m.axis_angle((0.0, 1.0, 0.0), turn), start)
    path = []
    for _ in range(int(round(seconds * hz))):
        path.append(laser.update(target, 1.0 / hz, weight))
    return target, path


class WeightedLaser(unittest.TestCase):
    """The laser's direction lags behind the aim and settles on it."""

    def test_no_weight_is_the_aim_exactly(self):
        laser = m.WeightedDirection()
        for d in ((0.0, 0.0, -1.0), (0.3, 0.1, -1.0), (-1.0, 0.0, 0.0)):
            self.assertEqual(laser.update(d, 1 / 90.0, 0.0), m.normalized(d))

    def test_it_lags_then_settles_exactly_on_the_aim(self):
        target, path = turn_laser(90.0, 2.0)
        first = angle(path[0], (0.0, 0.0, -1.0))
        self.assertTrue(0.0 < first < math.radians(30.0) * 0.2, math.degrees(first))  # on its way
        left = angle(path[int(WEIGHT * 90.0 * 3) - 1], target)  # (after about three weights: 95 %)
        self.assertTrue(0.0 < left < math.radians(30.0) * 0.06, math.degrees(left))
        self.assertEqual(path[-1], m.normalized(target), "settled exactly where the aim points")

    def test_the_same_in_time_at_any_frame_rate(self):
        for seconds in (1 / 6.0, 1 / 3.0):
            left = [angle(turn_laser(hz, seconds)[1][-1], turn_laser(hz, seconds)[0]) for hz in RATES]
            self.assertTrue(near(left[0], math.radians(30.0) * math.exp(-seconds / WEIGHT), 1e-9), left)
            self.assertTrue(max(left) - min(left) < 1e-9, left)

    def test_it_trails_a_turning_aim_by_the_weight(self):
        """Behind an aim turning steadily it trails by the speed x the weight (less half a frame:
        the aim is seen once a frame)."""
        for hz in RATES:
            laser = m.WeightedDirection()
            speed = 1.0  # radians a second
            for i in range(int(1.5 * hz) + 1):
                aim = m.qrot(m.axis_angle((0.0, 1.0, 0.0), speed * i / hz), (0.0, 0.0, -1.0))
                laser.update(aim, 1.0 / hz if i else 0.0, WEIGHT)
            lag = angle(laser.direction, aim)
            self.assertTrue(speed * (WEIGHT - 1.0 / hz) < lag < speed * WEIGHT, (hz, lag))

    def test_never_past_the_aim(self):
        target, path = turn_laser(72.0, 2.0, turn=math.radians(170.0))
        gone = [angle(d, (0.0, 0.0, -1.0)) for d in path]
        self.assertEqual(gone, sorted(gone), "always on its way, never back")
        self.assertTrue(all(g <= math.radians(170.0) + 1e-12 for g in gone))
        self.assertTrue(all(abs(d[1]) < 1e-12 for d in path), "the shortest way (about Y, no wobble)")

    def test_no_aim_and_back_starts_afresh(self):
        laser = m.WeightedDirection()
        laser.update((0.0, 0.0, -1.0), 0.0, WEIGHT)
        self.assertIsNone(laser.update(None, 1 / 90.0, WEIGHT))
        self.assertEqual(laser.update((1.0, 0.0, 0.0), 1 / 90.0, WEIGHT), (1.0, 0.0, 0.0), "no sweep from before")


STRONG = 0.3  # the laser's rest weight at Strong (vr_settings_core.SMOOTHING_WEIGHTS)
AHEAD = (0.0, 0.0, -1.0)


def shaky(rng, amp_deg, aim=AHEAD):
    """The aim turned by a random amount within +-amp_deg about X and about Y (a hand's tremor)."""
    q = m.qmul(m.axis_angle((0.0, 1.0, 0.0), math.radians(rng.uniform(-amp_deg, amp_deg))),
               m.axis_angle((1.0, 0.0, 0.0), math.radians(rng.uniform(-amp_deg, amp_deg))))
    return m.qrot(q, aim)


def rms(values):
    return math.sqrt(sum(v * v for v in values) / len(values))


class SteadyLaser(unittest.TestCase):
    """The drawn laser follows the aim with the One Euro filter (vr_math.SteadyDirection: Luca on
    the Quest, 2026-12-21: "sketching is a bit twitchy ... any slight movement of the pointer makes
    it twitch around"): heavy while the hand is still, light while it turns fast."""

    def still_hand(self, hz, weight=STRONG, amp_deg=0.3, seconds=8.0):
        """(the aim's, the laser's) RMS wobble (radians) about where a still, shaky hand points."""
        rng = random.Random(7)
        laser = m.SteadyDirection()
        laser.update(AHEAD, 0.0, weight)
        aims, drawn = [], []
        for i in range(int(seconds * hz)):
            aim = shaky(rng, amp_deg)
            out = laser.update(aim, 1.0 / hz, weight)
            if i >= hz:  # (the first second: settling into the shake)
                aims.append(angle(aim, AHEAD))
                drawn.append(angle(out, AHEAD))
        return rms(aims), rms(drawn)

    def test_a_still_hands_tremor_is_cut_more_than_five_times(self):
        for hz in RATES:
            shake, wobble = self.still_hand(hz)
            self.assertGreater(shake / wobble, 5.0, (hz, math.degrees(shake), math.degrees(wobble)))

    def test_it_is_steadier_than_the_fixed_weight_it_replaced(self):
        rng = random.Random(7)
        old = m.WeightedDirection()
        old.update(AHEAD, 0.0, 0.09)  # (Strong's laser before 2026-12-21)
        wobble = []
        for i in range(int(8 * 72)):
            out = old.update(shaky(rng, 0.3), 1.0 / 72.0, 0.09)
            if i >= 72:
                wobble.append(angle(out, AHEAD))
        self.assertLess(self.still_hand(72.0)[1], 0.7 * rms(wobble))

    def test_a_fast_sweep_is_followed_within_a_few_frames(self):
        """A 90 degree flick in a quarter of a second: the laser is within a couple of degrees of
        the aim as the hand stops, and on it (a tenth of a degree) a few frames later."""
        for hz in RATES:
            laser = m.SteadyDirection()
            laser.update(AHEAD, 0.0, STRONG)
            frames = int(0.25 * hz)
            for i in range(1, frames + 1):
                aim = m.qrot(m.axis_angle((0.0, 1.0, 0.0), math.radians(90.0) * i / frames), AHEAD)
                out = laser.update(aim, 1.0 / hz, STRONG)
            self.assertLess(math.degrees(angle(out, aim)), 2.0, hz)
            after = 0
            while angle(out, aim) > math.radians(0.1):
                out = laser.update(aim, 1.0 / hz, STRONG)
                after += 1
            self.assertLessEqual(after, 5, hz)
            self.assertGreater(laser.speed, 1.0, "the filter saw the hand turn fast")

    def test_off_is_the_aim_exactly(self):
        rng = random.Random(3)
        laser = m.SteadyDirection()
        for _ in range(50):
            aim = shaky(rng, 20.0)
            self.assertEqual(laser.update(aim, 1 / 90.0, 0.0), m.normalized(aim))

    def test_no_time_changes_nothing(self):
        laser = m.SteadyDirection()
        laser.update(AHEAD, 0.0, STRONG)
        turned = m.qrot(m.axis_angle((0.0, 1.0, 0.0), 0.5), AHEAD)
        self.assertEqual(laser.update(turned, 0.0, STRONG), m.normalized(AHEAD))
        self.assertEqual(laser.update(turned, -1.0, STRONG), m.normalized(AHEAD))
        self.assertEqual(laser.speed, 0.0)
        out = laser.update(turned, 1 / 90.0, STRONG)
        self.assertTrue(0.0 < angle(out, AHEAD) < 0.5, "then on its way")

    def test_it_settles_exactly_on_a_held_aim(self):
        laser = m.SteadyDirection()
        laser.update(AHEAD, 0.0, STRONG)
        aim = m.qrot(m.axis_angle((0.0, 1.0, 0.0), math.radians(10.0)), AHEAD)
        for _ in range(int(5 * 72)):
            out = laser.update(aim, 1 / 72.0, STRONG)
        self.assertEqual(out, m.normalized(aim))

    def test_no_aim_and_back_starts_afresh(self):
        laser = m.SteadyDirection()
        laser.update(AHEAD, 0.0, STRONG)
        self.assertIsNone(laser.update(None, 1 / 90.0, STRONG))
        self.assertEqual(laser.update((1.0, 0.0, 0.0), 1 / 90.0, STRONG), (1.0, 0.0, 0.0), "no sweep from before")

    def test_the_weight_falls_with_speed(self):
        self.assertEqual(m.steady_weight(0.0, 5.0), 0.0)
        self.assertTrue(near(m.steady_weight(STRONG, 0.0), STRONG))
        weights = [m.steady_weight(STRONG, s) for s in (0.0, 0.1, 1.0, 10.0)]
        self.assertEqual(weights, sorted(weights, reverse=True))
        self.assertLess(weights[-1], 0.01, "a flick: almost no weight")


def weighted(weight=WEIGHT):
    w = m.World()
    w.position = (0.0, 1.2, -0.5)
    return w, m.WorldGrab(w, weight)


def run(grab, hands, hz, seconds):
    """`seconds` of frames at `hz` with these hands; the world's state after each."""
    states = []
    for _ in range(int(round(seconds * hz))):
        grab.update(hands, 1.0 / hz)
        states.append(grab.world.state())
    return states


class WeightedGrab(unittest.TestCase):
    """The world follows a grab with weight: it lags behind where the hands put it and settles
    exactly there, also after the hands let go."""

    HAND0 = holding(0.1, 1.2, -0.4)
    HAND1 = holding(0.3, 1.2, -0.4)  # 20 cm to the right

    def reference(self, steps):
        """Where the hands put the world: the same grab with no weight."""
        w, g = weighted(0.0)
        for hands in steps:
            g.update(hands, 1 / 90.0)
        return w

    def test_it_lags_then_settles_exactly_where_the_hand_put_it(self):
        w, g = weighted()
        g.update([open_hand(), self.HAND0], 1 / 90.0)
        self.assertEqual(w.position, (0.0, 1.2, -0.5), "taking hold moves nothing")
        g.update([open_hand(), self.HAND1], 1 / 90.0)
        moved = w.position[0]
        self.assertTrue(0.0 < moved < 0.2 * 0.1, moved)  # part of the way, on its way
        self.assertFalse(g.settled())
        run(g, [open_hand(), self.HAND1], 90.0, 2.0)
        self.assertTrue(g.settled())
        want = self.reference([[open_hand(), self.HAND0], [open_hand(), self.HAND1]])
        self.assertEqual(w.state(), g.target.state(), "exactly the target")
        self.assertTrue(near(w.position, want.position, 1e-12), (w.position, want.position))

    def test_a_turn_of_the_hand_swings_it_round_the_hand(self):
        turned = holding(0.1, 1.2, -0.4, QUARTER_UP)
        w, g = weighted()
        g.update([open_hand(), self.HAND0], 1 / 90.0)
        hand = (0.1, 1.2, -0.4)
        reach = m.length(m.sub(w.position, hand))
        for state in run(g, [open_hand(), turned], 90.0, 2.0):
            self.assertTrue(near(m.length(m.sub(state[0], hand)), reach, 1e-9), "on the circle round the hand")
        want = self.reference([[open_hand(), self.HAND0], [open_hand(), turned]])
        self.assertTrue(near(w.position, want.position, 1e-12) and near(w.orientation, want.orientation, 1e-12))

    def test_the_same_in_time_at_any_frame_rate(self):
        for hand in (self.HAND1, holding(0.1, 1.2, -0.4, QUARTER_UP)):
            at = {}
            for hz in RATES:
                w, g = weighted()
                g.update([open_hand(), self.HAND0], 1.0 / hz)
                at[hz] = [run(g, [open_hand(), hand], hz, 1 / 6.0)[-1], run(g, [open_hand(), hand], hz, 1 / 6.0)[-1]]
            for k in range(2):
                for hz in RATES[1:]:
                    self.assertTrue(near(at[hz][k][0], at[RATES[0]][k][0], 1e-9), (hz, at[hz][k][0]))
                    self.assertTrue(near(at[hz][k][1], at[RATES[0]][k][1], 1e-9))

    def test_left_behind_by_the_speed_times_the_weight(self):
        speed = 0.5  # metres a second
        for hz in RATES:
            w, g = weighted()
            for i in range(int(1.5 * hz) + 1):
                g.update([open_hand(), holding(0.1 + speed * i / hz, 1.2, -0.4)], 1.0 / hz)
            lag = g.target.position[0] - w.position[0]
            self.assertTrue(speed * (WEIGHT - 1.0 / hz) < lag < speed * WEIGHT, (hz, lag))

    def test_let_go_it_finishes_settling_at_the_last_target(self):
        w, g = weighted()
        g.update([open_hand(), self.HAND0], 1 / 90.0)
        g.update([open_hand(), self.HAND1], 1 / 90.0)
        far = (False, ((0.9, 0.4, 0.3), (0, 0, 0, 1)))  # let go, and the hand moves away
        g.update([open_hand(), far], 1 / 90.0)
        self.assertFalse(g.settled(), "still on its way")
        path = run(g, [open_hand(), far], 90.0, 2.0)
        want = self.reference([[open_hand(), self.HAND0], [open_hand(), self.HAND1]])
        self.assertTrue(near(w.position, want.position, 1e-12), (w.position, want.position))
        self.assertTrue(g.settled())
        xs = [state[0][0] for state in path]
        self.assertEqual(xs, sorted(xs), "no overshoot: always on its way")
        self.assertTrue(all(x <= want.position[0] for x in xs))
        self.assertEqual(path[-1], path[-2], "settled: it no longer moves (no drift)")

    def test_two_hands_zoom_with_weight_about_the_point_between_them(self):
        w, g = weighted()
        near_hands = [holding(-0.1, 1.2, -0.5), holding(0.1, 1.2, -0.5)]
        apart = [holding(-0.3, 1.2, -0.5), holding(0.3, 1.2, -0.5)]
        g.update(near_hands, 1 / 90.0)
        middle = (0.0, 1.2, -0.5)
        under = w.to_design(m.add(middle, (0.05, 0.02, 0.0)))  # a point of the design near the middle
        g.update(apart, 1 / 90.0)
        self.assertTrue(1.0 < w.scale < 3.0, w.scale)
        self.assertFalse(g.snapped)
        run(g, apart, 90.0, 2.0)
        self.assertEqual(w.state(), g.target.state(), "exactly where the hands put it")
        self.assertTrue(near(w.scale, 3.0, 1e-12), w.scale)
        self.assertTrue(near(w.to_room(under), m.add(middle, (0.15, 0.06, 0.0)), 1e-9), "grown about the middle")

    def test_what_you_see_clicks_into_true_size(self):
        """Back near true size the world (as seen) snaps to exactly 1:1 too, with the buzz, the
        point between the hands staying put."""
        w, g = weighted()
        g.update([holding(-0.1, 1.2, -0.5), holding(0.1, 1.2, -0.5)], 1 / 90.0)
        run(g, [holding(-0.3, 1.2, -0.5), holding(0.3, 1.2, -0.5)], 90.0, 2.0)
        back = [holding(-0.104, 1.2, -0.5), holding(0.104, 1.2, -0.5)]  # (1.04x: true size)
        snaps, scales = [], []
        for _ in range(int(2.0 * 90)):
            g.update(back, 1 / 90.0)
            snaps.append(g.snapped)
            scales.append(w.scale)
        self.assertEqual(g.target.scale, 1.0)
        self.assertEqual(snaps.count(True), 1, "one buzz")
        at = snaps.index(True)
        self.assertEqual(scales[at], 1.0)
        band = m.WorldGrab.SNAP_BAND
        self.assertTrue(1.0 + band <= scales[at - 1] < 1.0 + 2 * band, "it clicks as it comes into the band")
        self.assertTrue(all(s == 1.0 for s in scales[at:]), "it stays exactly 1:1")
        self.assertTrue(at > 3, "it lags into true size, as anywhere else")
        self.assertTrue(near(w.position, (0.0, 1.2, -0.5), 1e-9))

    def test_the_stick_zoom_while_it_settles(self):
        """Something else moved the world (the right stick's zoom_about): the target moves the
        same way, the world settles there."""
        w, g = weighted()
        g.update([open_hand(), self.HAND0], 1 / 90.0)
        g.update([open_hand(), self.HAND1], 1 / 90.0)
        g.update([open_hand(), open_hand()], 1 / 90.0)  # let go: still on its way
        point = (0.2, 1.0, -0.6)
        m.zoom_about(w, point, 2.0)
        run(g, [open_hand(), open_hand()], 90.0, 2.0)
        want = self.reference([[open_hand(), self.HAND0], [open_hand(), self.HAND1]])
        want.position = m.add(point, m.mul(m.sub(want.position, point), 2.0))
        self.assertEqual(w.scale, 2.0)
        self.assertTrue(near(w.position, want.position, 1e-9), (w.position, want.position))

    def test_the_stick_zoom_while_a_hand_holds_carries_on(self):
        w, g = weighted(0.0)
        g.update([open_hand(), self.HAND0], 1 / 90.0)
        m.zoom_about(w, (0.2, 1.0, -0.6), 2.0)
        zoomed = w.state()
        g.update([open_hand(), self.HAND0], 1 / 90.0)
        self.assertTrue(near(w.position, zoomed[0], 1e-12) and w.scale == 2.0, "the hand carries the zoomed world")
        g.update([open_hand(), self.HAND1], 1 / 90.0)
        self.assertTrue(near(m.sub(w.position, zoomed[0]), (0.2, 0.0, 0.0), 1e-12))
        self.assertEqual(w.scale, 2.0)

    def test_taking_hold_again_while_it_settles_never_jumps(self):
        w, g = weighted()
        g.update([open_hand(), self.HAND0], 1 / 90.0)
        g.update([open_hand(), self.HAND1], 1 / 90.0)
        g.update([open_hand(), open_hand(0.5, 1.0, -0.4)], 1 / 90.0)  # let go, moved away
        twin_w, twin = weighted()
        twin_w.position, twin.target = w.position, g.target.copy()  # (a twin left alone to settle)
        twin._left = twin_w.state()
        g.update([open_hand(), holding(0.5, 1.0, -0.4)], 1 / 90.0)  # held again, elsewhere
        twin.update([open_hand(), open_hand()], 1 / 90.0)
        self.assertTrue(near(w.position, twin_w.position, 1e-12), "it goes on settling: no jump")
        g.update([open_hand(), holding(0.5, 1.1, -0.4)], 1 / 90.0)
        self.assertTrue(near(g.target.position, m.add(twin.target.position, (0.0, 0.1, 0.0)), 1e-12),
                        "the hand moves it on from where it was going")

    def test_no_weight_is_the_grab_exactly(self):
        w, g = weighted(0.0)
        g.update([open_hand(), self.HAND0], 1 / 90.0)
        g.update([open_hand(), self.HAND1], 1 / 90.0)
        self.assertTrue(near(w.position, (0.2, 1.2, -0.5), 1e-12))
        self.assertTrue(g.settled())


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


class Fit(unittest.TestCase):
    HEAD = ((0.0, 1.6, 0.0), (0.0, 0.0, 0.0, 1.0))

    def size(self, size_mm):
        w = m.World()
        m.fit_in_front(w, self.HEAD, size_mm)
        return w, size_mm * w.scale / 1000.0

    def test_small_and_big_designs_come_out_the_same_size(self):
        for size_mm in (15.0, 120.0, 3000.0):
            w, size = self.size(size_mm)
            self.assertAlmostEqual(size, m.FIT_SIZE_M, places=6)
            self.assertLess(w.position[2], -0.4)  # (ahead of you, not in your face)

    def test_true_size_when_it_is_about_that(self):
        self.assertEqual(self.size(440.0)[0].scale, 1.0)

    def test_within_the_zoom_s_limits(self):
        self.assertEqual(self.size(1.0)[0].scale, m.WorldGrab.MAX_SCALE)
        self.assertEqual(self.size(1e9)[0].scale, m.WorldGrab.MIN_SCALE)


class SteadyHand(unittest.TestCase):
    """The laser of a hand that shakes (Fission180Tests/gui/vr_shake.py), 2026-12-22."""

    def test_the_hands_place_loses_its_tremor(self):
        steady, raw, drawn = m.SteadyPoint(), [], []
        for f in range(720):
            place = vr_shake.place(f / 72.0)
            out = steady.update(place, 1 / 72.0, 0.3)
            if f > 72:
                raw.append(place[0])
                drawn.append(out[0])
        self.assertGreater((max(raw) - min(raw)) / (max(drawn) - min(drawn)), 5.0)

    def test_a_moving_hand_is_followed_at_once(self):
        steady = m.SteadyPoint()
        for f in range(72):
            at = (f / 72.0, 0.0, 0.0)  # a metre a second
            out = steady.update(at, 1 / 72.0, 0.3)
            self.assertLessEqual(m.length(m.sub(out, at)), m.SteadyPoint.LIMIT + 1e-12)
        self.assertIsNone(steady.update(None, 1 / 72.0, 0.3))
        self.assertEqual(steady.update((5.0, 0.0, 0.0), 1 / 72.0, 0.3), (5.0, 0.0, 0.0))
        self.assertEqual(steady.update((6.0, 0.0, 0.0), 1 / 72.0, 0.0), (6.0, 0.0, 0.0), "smoothing off")

    def pulled(self, trigger, turn=lambda f: 0.0, frames=40):
        """[the laser's direction] over frames: the hand creeps 0.01 degrees a frame (+ turn)."""
        hold, out = m.PullHold(), []
        for f in range(frames):
            a = math.radians(0.01 * f + turn(f))
            way = (math.sin(a), 0.0, -math.cos(a))
            got = hold.update((0.0, 0.0, 0.0), way, way, trigger(f), 1 / 72.0)[1]
            out.append(round(math.degrees(math.asin(got[0])), 4))
        return out

    def test_the_press_goes_where_the_laser_was_before_the_pull(self):
        # the finger closes from frame 20 on, 0.2 a frame: the press counts at frame 22 (0.6)
        out = self.pulled(lambda f: min(max(f - 19, 0) * 0.2, 1.0), lambda f: 0.4 * max(f - 19, 0) if f < 23 else 1.0)
        self.assertAlmostEqual(out[19], 0.19, 3)
        self.assertEqual(len(set(out[20:23])), 1)
        self.assertLess(out[22], 0.19)
        self.assertGreater(out[22], 0.15)
        self.assertGreater(out[23], 1.0, "after the press the laser is the hand's again")

    def test_a_resting_finger_does_not_stop_the_laser(self):
        out = self.pulled(lambda f: 0.2 if f > 5 else 0.0, frames=80)
        self.assertAlmostEqual(out[79], 0.79, 3)
        # ... and a pull from there holds it all the same
        out = self.pulled(lambda f: 0.0 if f < 5 else 0.2 if f < 150 else min(0.2 + 0.2 * (f - 149), 1.0), frames=160)
        self.assertEqual(out[150], out[151])
        self.assertLess(out[151], 1.5)

    def test_a_hand_on_its_way_is_not_held(self):
        out = self.pulled(lambda f: min(max(f - 19, 0) * 0.05, 1.0), lambda f: 1.5 * max(f - 19, 0), frames=26)
        self.assertGreater(out[23], 5.0)


if __name__ == "__main__":
    unittest.main()
