# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Home page in VR (fission180/vr_home_core.py): a big panel placed in the room in front of
you once when it appears (Luca, 2026-12-14: "There's no home screen. So having a home tab is kind
of useless"): where it goes, how big it is, when VR looks again which design is in front.
Runs without FreeCAD."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_math as m  # noqa: E402
from fission180 import vr_home_core as core  # noqa: E402

LEVEL = ((0.0, 1.6, 0.0), (0.0, 0.0, 0.0, 1.0))  # looking along -Z
TURNED = ((0.3, 1.5, 0.2), m.axis_angle((0.0, 1.0, 0.0), math.radians(70.0)))  # looking 70 degrees left
TILTED = ((0.0, 1.6, 0.0), m.qmul(m.axis_angle((0.0, 1.0, 0.0), math.radians(-30.0)),
                                  m.axis_angle((1.0, 0.0, 0.0), math.radians(-50.0))))  # looking down, right


def near(a, b, tol=1e-6):
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(near(x, y, tol) for x, y in zip(a, b))
    return abs(a - b) < tol


def flat(v):
    return m.normalized((v[0], 0.0, v[2]))


def heading_angle(head, point):
    """Degrees from the head's flat heading to the point, positive to the RIGHT."""
    fwd = flat(m.forward(head[1]))
    to = flat(m.sub(point, head[0]))
    side = fwd[0] * to[2] - fwd[2] * to[0]  # (minus the y of fwd x to: positive to the right)
    return math.degrees(math.atan2(side, m.dot(fwd, to)))


class ScreenPose(unittest.TestCase):
    """Placed once in front of you like a screen: never tilted sideways, facing your eyes."""

    def test_straight_ahead(self):
        pose = core.screen_pose(LEVEL, 1.0, drop=0.1)
        self.assertTrue(near(pose[0], (0.0, 1.5, -1.0)))

    def test_faces_the_eyes(self):
        for head in (LEVEL, TURNED, TILTED):
            for turn in (0.0, math.radians(35.0)):
                pose = core.screen_pose(head, 0.9, drop=0.15, right=turn)
                normal = m.qrot(pose[1], (0.0, 0.0, 1.0))  # (the picture faces +Z)
                to_eye = m.normalized(m.sub(head[0], pose[0]))
                self.assertGreater(m.dot(normal, to_eye), 0.9999, (head, turn))

    def test_upright(self):
        """Its top edge level: the picture's x axis has no height (no roll)."""
        for head in (LEVEL, TURNED, TILTED):
            pose = core.screen_pose(head, 1.0, drop=0.12, right=math.radians(35.0))
            x = m.qrot(pose[1], (1.0, 0.0, 0.0))
            y = m.qrot(pose[1], (0.0, 1.0, 0.0))
            self.assertTrue(near(x[1], 0.0, 1e-9), x)
            self.assertGreater(y[1], 0.9)  # (up, leaning back a little towards the eyes)

    def test_only_the_heading_counts(self):
        """Looking down at the floor or up at the ceiling: still at eye height, ahead."""
        pose = core.screen_pose(TILTED, 1.0, drop=0.1)
        self.assertTrue(near(pose[0][1], 1.5))
        self.assertTrue(near(m.length(m.sub((pose[0][0], 0, pose[0][2]), (0, 0, 0))), 1.0))
        self.assertTrue(near(heading_angle(TILTED, pose[0]), 0.0, 1e-6))

    def test_turned_heads(self):
        pose = core.screen_pose(TURNED, 1.0)
        self.assertTrue(near(heading_angle(TURNED, pose[0]), 0.0, 1e-6))
        horizontal = m.sub(pose[0], TURNED[0])
        self.assertTrue(near(math.hypot(horizontal[0], horizontal[2]), 1.0))

    def test_to_the_right(self):
        pose = core.screen_pose(LEVEL, 0.8, right=math.radians(45.0))
        self.assertGreater(pose[0][0], 0.5)  # (+X: the right of someone looking along -Z)
        self.assertTrue(near(heading_angle(LEVEL, pose[0]), 45.0, 1e-6))
        pose = core.screen_pose(TURNED, 0.8, right=math.radians(45.0))
        self.assertTrue(near(heading_angle(TURNED, pose[0]), 45.0, 1e-6))

    def test_straight_up_or_down(self):
        """A head looking straight down has no heading: straight ahead along -Z of the room."""
        down = ((0.0, 1.6, 0.0), m.axis_angle((1.0, 0.0, 0.0), -math.pi / 2))
        pose = core.screen_pose(down, 1.0)
        self.assertTrue(all(math.isfinite(c) for c in pose[0] + pose[1]))
        self.assertTrue(near(m.length(m.sub((pose[0][0], 1.6, pose[0][2]), (0.0, 1.6, 0.0))), 1.0))


class Fit(unittest.TestCase):
    def test_small_keeps_its_pixels_per_metre(self):
        w, h, density = core.fit(440, 330, 1100.0, 1.3, 0.8)
        self.assertTrue(near((w, h, density), (0.4, 0.3, 1100.0)))

    def test_too_wide_or_too_tall_shrinks(self):
        w, h, density = core.fit(2600, 900, 1100.0, 1.3, 0.8)
        self.assertTrue(near(w, 1.3) and near(density, 2000.0))
        w, h, density = core.fit(500, 1200, 1500.0, 0.5, 0.6)
        self.assertTrue(near(h, 0.6) and near(density, 2000.0) and near(w, 0.25))

    def test_never_zero(self):
        w, h, density = core.fit(0, 0, 1100.0, 1.3, 0.8)
        self.assertGreater(w, 0.0)
        self.assertGreater(h, 0.0)

    def test_home_is_readable_and_fits_the_view(self):
        """Fission's 13 px text at least 0.5 degrees tall (the Quest 3 shows ~25 pixels a degree)
        on a desktop up to 2000 px wide, and the page never wider than about 70 degrees."""
        for page_w, page_h in ((1200, 700), (1800, 926), (2000, 1100)):
            w, h, density = core.fit(page_w, page_h, core.HOME_PX_PER_M, core.HOME_MAX_W, core.HOME_MAX_H)
            text = 13.0 / density
            self.assertGreater(math.degrees(math.atan2(text, core.HOME_DISTANCE)), 0.5, (page_w, density))
            self.assertLess(math.degrees(2 * math.atan2(w / 2.0, core.HOME_DISTANCE)), 70.5, (page_w, w))

    def test_home_straight_ahead(self):
        self.assertTrue(near(heading_angle(LEVEL, core.home_pose(LEVEL)[0]), 0.0, 1e-6))
        self.assertTrue(near(core.home_pose(LEVEL)[0][1], 1.6 - core.HOME_DROP))


def hands(left=None, right=None):
    """The grips: a position (or a whole pose) for a hand that holds, None for one that does not."""
    out = []
    for hand in (left, right):
        if hand is None:
            out.append((False, ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))))
        elif len(hand) == 3:
            out.append((True, (hand, (0.0, 0.0, 0.0, 1.0))))
        else:
            out.append((True, hand))
    return out


class ThePlaceOfTheScreen(unittest.TestCase):
    """core.ScreenPlace: the one big screen (Home, a drawing, a schematic): in front of you when it
    comes, then where the grips put it."""

    def place(self, saved=None):
        return core.ScreenPlace(saved)

    def test_placed_once_in_front(self):
        place = self.place()
        self.assertTrue(near(place.update(True, LEVEL, 0.0), core.home_pose(LEVEL)))
        self.assertTrue(place.fresh)
        self.assertTrue(near(place.update(True, TURNED, 0.1), core.home_pose(LEVEL)))  # (never follows the head)
        self.assertFalse(place.fresh)
        self.assertEqual(place.scale, 1.0)

    def test_waits_for_a_head(self):
        place = self.place()
        self.assertIsNone(place.update(True, None, 0.0))
        self.assertTrue(near(place.update(True, LEVEL, 0.1), core.home_pose(LEVEL)))

    def test_not_wanted_and_back_after_a_while_is_in_front_again(self):
        place = self.place()
        place.update(True, LEVEL, 0.0)
        self.assertIsNone(place.update(False, LEVEL, 1.0))
        place.update(False, LEVEL, 1.0 + core.KEEP_S + 0.1)
        self.assertTrue(near(place.update(True, TURNED, 5.0), core.home_pose(TURNED)))

    def test_from_page_to_page_it_stays(self):
        """(a new circuit shows its 3D view for a moment before its schematic comes: no visit)"""
        place = self.place()
        place.update(True, LEVEL, 0.0)
        place.update(False, LEVEL, 1.0)
        place.update(False, LEVEL, 1.0 + 0.5 * core.KEEP_S)
        self.assertTrue(near(place.update(True, TURNED, 1.1 + 0.5 * core.KEEP_S), core.home_pose(LEVEL)))
        self.assertFalse(place.fresh)

    def test_one_grip_moves_and_turns_it_as_the_design(self):
        place = self.place()
        start = place.update(True, LEVEL, 0.0)
        world = m.World()
        world.position, world.orientation = start
        design = m.WorldGrab(world)
        turned = ((0.4, 1.5, -0.2), m.axis_angle((0.0, 1.0, 0.0), 0.5))
        for hand in ((0.2, 1.3, -0.3), turned):
            place.hold(hands(right=hand), 0.01, LEVEL)
            design.update(hands(right=hand), 0.01)
        self.assertTrue(near(place.pose, (world.position, world.orientation)))
        self.assertGreater(m.length(m.sub(place.pose[0], start[0])), 0.2)
        self.assertEqual(place.scale, 1.0)

    def test_both_grips_apart_make_it_bigger_where_it_is(self):
        """The design grows about the point between the hands; a screen a metre away would go twice as
        far with it and look hardly bigger. It grows about its own spot in front of the hands."""
        place = self.place()
        centre, turn = place.update(True, LEVEL, 0.0)
        place.hold(hands((-0.15, 1.3, -0.3), (0.15, 1.3, -0.3)), 0.01, LEVEL)
        place.hold(hands((-0.3, 1.3, -0.3), (0.3, 1.3, -0.3)), 0.01, LEVEL)
        self.assertAlmostEqual(place.scale, 2.0)
        normal = m.qrot(turn, (0.0, 0.0, 1.0))
        self.assertTrue(near(place.pose[1], turn))
        self.assertAlmostEqual(m.dot(m.sub(place.pose[0], centre), normal), 0.0)  # (no nearer, no further)
        spot = m.sub((0.0, 1.3, -0.3), m.mul(normal, m.dot(m.sub((0.0, 1.3, -0.3), centre), normal)))
        self.assertTrue(near(m.sub(place.pose[0], spot), m.mul(m.sub(centre, spot), 2.0)))  # (what is there stays)

    def test_both_grips_move_and_turn_it(self):
        place = self.place()
        centre, _turn = place.update(True, LEVEL, 0.0)
        place.hold(hands((-0.15, 1.3, -0.3), (0.15, 1.3, -0.3)), 0.01, LEVEL)
        place.hold(hands((0.05, 1.4, -0.3), (0.35, 1.4, -0.3)), 0.01, LEVEL)
        self.assertTrue(near(place.pose[0], m.add(centre, (0.2, 0.1, 0.0))))
        self.assertAlmostEqual(place.scale, 1.0)

    def test_its_limits(self):
        place = self.place()
        place.update(True, LEVEL, 0.0)
        for apart, scale in ((9.0, core.SCREEN_MAX), (0.001, core.SCREEN_MIN)):
            place.hold(hands(), 0.01, LEVEL)
            place.hold(hands((-0.15, 1.3, -0.3), (0.15, 1.3, -0.3)), 0.01, LEVEL)
            place.hold(hands((-apart / 2, 1.3, -0.3), (apart / 2, 1.3, -0.3)), 0.01, LEVEL)
            self.assertAlmostEqual(place.scale, scale)
        place.hold(hands(), 0.01, LEVEL)
        for z in (0.0, -20.0):  # (one hand carries it off: never further than SCREEN_FAR from the eyes)
            place.hold(hands(right=(0.0, 1.3, z)), 0.01, LEVEL)
        self.assertAlmostEqual(m.length(m.sub(place.pose[0], LEVEL[0])), core.SCREEN_FAR, places=5)

    def test_the_normal_size_clicks_in(self):
        place = self.place("1.5,1.0")
        place.update(True, LEVEL, 0.0)
        place.hold(hands((-0.15, 1.3, -0.3), (0.15, 1.3, -0.3)), 0.01, LEVEL)
        apart = 0.15 / 1.5 * 1.03
        self.assertTrue(place.hold(hands((-apart, 1.3, -0.3), (apart, 1.3, -0.3)), 0.01, LEVEL))  # (a buzz)
        self.assertEqual(place.scale, 1.0)

    def test_reset_puts_it_back_in_front_at_its_normal_size(self):
        place = self.place("2.5,1.7")
        place.update(True, LEVEL, 0.0)
        place.hold(hands(right=(0.2, 1.3, -0.3)), 0.01, LEVEL)
        place.hold(hands(right=(1.2, 1.9, 0.3)), 0.01, LEVEL)
        place.reset(TURNED)
        self.assertEqual(place.scale, 1.0)
        self.assertTrue(near(place.pose, core.home_pose(TURNED)))
        self.assertEqual(core.read_size(place.chosen()), (1.0, core.HOME_DISTANCE))  # (kept from now on)

    def test_the_size_last_chosen_comes_back(self):
        place = self.place()
        place.update(True, LEVEL, 0.0)
        self.assertIsNone(place.chosen())  # (nothing chosen: nothing to keep)
        place.hold(hands((-0.15, 1.3, -0.3), (0.15, 1.3, -0.3)), 0.01, LEVEL)
        place.hold(hands((-0.3, 1.3, -0.5), (0.3, 1.3, -0.5)), 0.01, LEVEL)
        self.assertIsNone(place.chosen())  # (still held)
        place.hold(hands(), 0.01, LEVEL)
        saved = place.chosen()
        self.assertIsNotNone(saved)
        self.assertIsNone(place.chosen())  # (once)
        again = self.place(saved)
        pose = again.update(True, TURNED, 0.0)
        self.assertAlmostEqual(again.scale, 2.0, places=2)
        self.assertAlmostEqual(m.length(m.sub(pose[0], TURNED[0])), m.length(m.sub(place.pose[0], LEVEL[0])), places=2)
        self.assertAlmostEqual(heading_angle(TURNED, pose[0]), 0.0, places=5)  # (straight ahead again)

    def test_a_size_that_makes_no_sense(self):
        for text in (None, "", "x", "0,0", "nan,1", "1e9,1e9", "2", "2,3,4"):
            scale, distance = core.read_size(text)
            self.assertTrue(core.SCREEN_MIN <= scale <= core.SCREEN_MAX, text)
            self.assertTrue(core.SCREEN_NEAR <= distance <= core.SCREEN_FAR, text)
        self.assertEqual(core.read_size("junk"), (1.0, core.HOME_DISTANCE))

    def test_it_follows_the_hands_with_weight(self):
        """The VR setting Smoothing, as for the design: it lags, then settles where the hands put it."""
        place = self.place()
        start = place.update(True, LEVEL, 0.0)
        place.hold(hands(right=(0.0, 1.3, -0.3)), 0.01, LEVEL, weight=0.1)
        place.hold(hands(right=(0.5, 1.3, -0.3)), 0.01, LEVEL, weight=0.1)
        self.assertLess(place.pose[0][0], 0.1)
        for _ in range(300):
            place.hold(hands(right=(0.5, 1.3, -0.3)), 0.01, LEVEL, weight=0.1)
        self.assertTrue(near(place.pose[0], m.add(start[0], (0.5, 0.0, 0.0)), 1e-4))


class EyeDistance(unittest.TestCase):
    def test_to_the_nearest_spot(self):
        pose = core.screen_pose(LEVEL, 2.0)
        self.assertAlmostEqual(core.eye_distance(pose, 1.4, 0.8, LEVEL[0]), 2.0)
        self.assertAlmostEqual(core.eye_distance(pose, 1.4, 0.8, m.add(LEVEL[0], (0.5, 0.0, 0.0))), 2.0)
        self.assertAlmostEqual(core.eye_distance(pose, 1.4, 0.8, m.add(LEVEL[0], (2.2, 0.0, 0.0))), math.hypot(2.0, 1.5))


class Sharp(unittest.TestCase):
    """core.picture_ratio: the picture's own pixels for one of the page's, so that text stays sharp when the
    screen is made bigger (or pulled near)."""

    PAGE = (1540, 880)

    def ratio(self, scale, distance, now=1.0):
        return core.picture_ratio(core.HOME_PX_PER_M / scale, distance, self.PAGE, now)

    def test_the_normal_size_is_the_pages_own_picture(self):
        self.assertEqual(self.ratio(1.0, 1.0), 1.0)
        self.assertEqual(self.ratio(0.3, 1.0), 1.0)

    def test_bigger_or_nearer_is_finer(self):
        self.assertEqual(self.ratio(1.5, 1.0), 1.5)
        self.assertEqual(self.ratio(2.0, 1.0), 2.0)
        self.assertEqual(self.ratio(1.0, 0.5), 2.0)
        self.assertEqual(self.ratio(3.0, 3.0), 1.0)  # (three times as big, three times as far: the same to the eye)

    def test_never_more_than_the_quest_can_take(self):
        for scale in (1.0, 2.0, 6.0):
            for page in ((1540, 880), (1920, 1080), (2560, 1400), (3800, 2100)):
                ratio = core.picture_ratio(core.HOME_PX_PER_M / scale, 0.7, page, 1.0)
                self.assertGreaterEqual(ratio, 1.0)
                if ratio > 1.0:
                    self.assertLessEqual(page[0] * page[1] * ratio * ratio, core.PICTURE_MAX_PX)
                    self.assertLessEqual(max(page) * ratio, core.PICTURE_MAX_SIDE)

    def test_a_little_nearer_and_back_does_not_switch_it(self):
        edge = next(d / 1000.0 for d in range(1000, 400, -1) if self.ratio(1.0, d / 1000.0) > 1.0)
        self.assertEqual(self.ratio(1.0, edge + 0.02, now=1.5), 1.5)  # (it was finer: it stays so for a while)
        self.assertEqual(self.ratio(1.0, edge + 0.25, now=1.5), 1.0)


class TheLasersReach(unittest.TestCase):
    """core.laser_reach_px: how near to a pin or a trace the laser has to be, in the page's pixels."""

    def test_the_same_angle_at_every_size(self):
        near_px = core.laser_reach_px(1100.0, 1.0)
        self.assertAlmostEqual(near_px, 11.5, delta=0.6)  # (0.6 degrees: 1 cm on a screen a metre away)
        self.assertAlmostEqual(core.laser_reach_px(550.0, 2.0), near_px)
        self.assertLess(core.laser_reach_px(700.0, 1.0), near_px)

    def test_never_finer_than_the_mouse_nor_coarser_than_a_finger(self):
        self.assertEqual(core.laser_reach_px(100.0, 1.0), core.REACH_LEAST)
        self.assertEqual(core.laser_reach_px(5000.0, 3.0), core.REACH_MOST)


class Pan(unittest.TestCase):
    """core.pan_px: the left stick moves a flat page inside its screen."""

    def test_the_middle_is_still(self):
        self.assertIsNone(core.pan_px((0.05, -0.1), 0.02))

    def test_all_the_way(self):
        x, y = core.pan_px((1.0, 0.0), 0.1)
        self.assertAlmostEqual(x, core.PAN_PX_S * 0.1)
        self.assertEqual(y, 0.0)
        self.assertLess(core.pan_px((0.0, 1.0), 0.1)[1], 0.0)  # (pushed away: what is above)

    def test_from_the_edge_of_the_dead_zone_it_starts_slowly(self):
        x, _y = core.pan_px((core.PAN_DEAD + 0.02, 0.0), 0.1)
        self.assertTrue(0.0 < x < 0.05 * core.PAN_PX_S * 0.1)

    def test_a_long_pause_is_no_jump(self):
        self.assertAlmostEqual(core.pan_px((1.0, 0.0), 5.0)[0], core.PAN_PX_S * 0.1)


class Follow(unittest.TestCase):
    """VR looks which design is in front every FOLLOW_EVERY_S, and at once when Home comes to
    the front or goes (the Home page or the design shows from that frame)."""

    def test_every_half_second(self):
        self.assertTrue(core.follow_due(10.0, None, 0.5, False, False))
        self.assertFalse(core.follow_due(10.2, 10.0, 0.5, False, False))
        self.assertTrue(core.follow_due(10.5, 10.0, 0.5, False, False))

    def test_home_changed_is_at_once(self):
        self.assertTrue(core.follow_due(10.1, 10.0, 0.5, True, False))
        self.assertTrue(core.follow_due(10.1, 10.0, 0.5, False, True))

    def test_clock_went_back(self):
        self.assertTrue(core.follow_due(5.0, 10.0, 0.5, False, False))


class BeforeHome(unittest.TestCase):
    """The review of round 4: visiting Home reset the design's VR world (its zoom, where the grips
    had put it). The design shown when Home came is kept with its world; the same design back
    after Home gets that world back; another design (or the kept one closed meanwhile) is put in
    front of you afresh, as before."""

    def test_the_same_design_back_gets_its_world(self):
        before = core.BeforeHome()
        before.leave("Design", 101, "world-1")
        self.assertEqual(before.back("Design", 101), "world-1")
        self.assertIsNone(before.back("Design", 101), "once: then it is forgotten")

    def test_another_design_is_put_in_front_afresh(self):
        before = core.BeforeHome()
        before.leave("Design", 101, "world-1")
        self.assertIsNone(before.back("Other", 202))
        self.assertIsNone(before.back("Design", 101), "forgotten once another design came")

    def test_the_same_name_another_scene_is_another_design(self):
        """(a design closed and opened again gets its name back, with a new 3D view)"""
        before = core.BeforeHome()
        before.leave("Design", 101, "world-1")
        self.assertIsNone(before.back("Design", 303))

    def test_closed_meanwhile(self):
        before = core.BeforeHome()
        before.leave("Design", 101, "world-1")
        before.forget("Other")
        before.forget(None)
        self.assertEqual(before.kept_for(), "Design")
        before.forget("Design")
        self.assertIsNone(before.kept_for())
        self.assertIsNone(before.back("Design", 101))

    def test_nothing_shown_before_home(self):
        before = core.BeforeHome()
        self.assertIsNone(before.back("Design", 101))
        before.leave(None, None, "world-1")
        self.assertIsNone(before.back("Design", 101))
        before.leave("Design", None, "world-1")
        self.assertIsNone(before.back("Design", None))

    def test_home_again_keeps_the_newest(self):
        before = core.BeforeHome()
        before.leave("Design", 101, "world-1")
        before.leave("Design", 101, "world-2")
        self.assertEqual(before.back("Design", 101), "world-2")


class TypingNote(unittest.TestCase):
    """A text box of a screen with the keyboard that neither VR's text keyboard nor the number
    pad serves gets the note (spec 8b); one they serve does not (they come for it)."""

    def test_when(self):
        self.assertTrue(core.typing_note(True, "text"))
        self.assertFalse(core.typing_note(True, "number"))  # (the number pad comes for those)
        self.assertFalse(core.typing_note(True, "keyboard"))  # (VR's text keyboard comes: Home's search)
        self.assertFalse(core.typing_note(True, None))
        self.assertFalse(core.typing_note(False, "text"))


if __name__ == "__main__":
    unittest.main()
