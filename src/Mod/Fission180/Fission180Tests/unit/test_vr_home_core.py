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


class Placement(unittest.TestCase):
    """Placed once when it appears (a screen, not a sticker on the eyes): the head moving later
    does not move it; gone and back: placed again where you look then."""

    def test_placed_once(self):
        place = core.Placement(lambda head: core.screen_pose(head, 1.0))
        self.assertIsNone(place.update(False, LEVEL))
        first = place.update(True, LEVEL)
        self.assertTrue(near(first[0], (0.0, 1.6, -1.0)))
        self.assertTrue(place.fresh)
        self.assertEqual(place.update(True, TURNED), first)
        self.assertFalse(place.fresh)

    def test_waits_for_a_head(self):
        place = core.Placement(lambda head: core.screen_pose(head, 1.0))
        self.assertIsNone(place.update(True, None))
        self.assertIsNotNone(place.update(True, LEVEL))

    def test_gone_and_back_is_placed_again(self):
        place = core.Placement(lambda head: core.screen_pose(head, 1.0))
        place.update(True, LEVEL)
        self.assertIsNone(place.update(False, TURNED))
        again = place.update(True, TURNED)
        self.assertTrue(near(heading_angle(TURNED, again[0]), 0.0, 1e-6))

    def test_forget(self):
        place = core.Placement(lambda head: core.screen_pose(head, 1.0))
        place.update(True, LEVEL)
        place.forget()
        self.assertTrue(near(heading_angle(TURNED, place.update(True, TURNED)[0]), 0.0, 1e-6))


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
