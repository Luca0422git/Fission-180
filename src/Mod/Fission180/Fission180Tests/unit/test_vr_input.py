# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reading the headset's controllers and hands once per frame (fission180/vr_input.py): buttons
with "went down this frame" / "let go" / "held for", trigger and grip with a dead band, a tracked
hand's pinch. Runs without FreeCAD."""

import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_input as vi  # noqa: E402
from fission180 import vr_math as m  # noqa: E402

GRIP = (0.1, 1.0, -0.3, 0, 0, 0, 1)


def frames(*dicts):
    out, prev = [], None
    for d in dicts:
        prev = vi.read(d, prev)
        out.append(prev)
    return out


class Basics(unittest.TestCase):
    def test_blank_frame(self):
        f = vi.read(vi.frame_dict(1.0), None)
        self.assertEqual(f.time, 1.0)
        self.assertEqual(f.dt, 0.0)
        self.assertTrue(f.render)
        self.assertIsNone(f.head)
        self.assertEqual([h.index for h in f.hands], [0, 1])
        self.assertTrue(all(h.source is None and h.grip is None for h in f.hands))
        self.assertFalse(f.hands[1].down("trigger"))

    def test_controller(self):
        d = vi.frame_dict(2.0, head=(0, 1.6, 0, 0, 0, 0, 1), right=vi.hand_dict(grip=GRIP, aim=GRIP, trigger=0.9, stick=(0.2, -0.5)))
        f = vi.read(d, None)
        r = f.hands[1]
        self.assertEqual(r.source, "controller")
        self.assertEqual(r.grip, ((0.1, 1.0, -0.3), (0, 0, 0, 1)))
        self.assertEqual(f.head[0], (0, 1.6, 0))
        self.assertTrue(r.down("trigger"))
        self.assertTrue(r.pressed("trigger"))
        self.assertEqual(r.stick, (0.2, -0.5))
        self.assertEqual(r.trigger, 0.9)

    def test_dt(self):
        a, b = frames(vi.frame_dict(1.0), vi.frame_dict(1.011))
        self.assertAlmostEqual(b.dt, 0.011)
        c = vi.read(vi.frame_dict(5.0), b)
        self.assertLessEqual(c.dt, 0.1, "a long pause never makes one huge step")


class Edges(unittest.TestCase):
    def test_press_hold_release(self):
        up = vi.hand_dict(grip=GRIP, secondary=False)
        down = vi.hand_dict(grip=GRIP, secondary=True)
        f1, f2, f3, f4 = frames(
            vi.frame_dict(0.0, right=up),
            vi.frame_dict(0.1, right=down),
            vi.frame_dict(0.5, right=down),
            vi.frame_dict(0.6, right=up),
        )
        r2, r3, r4 = f2.hands[1], f3.hands[1], f4.hands[1]
        self.assertTrue(r2.pressed("secondary") and not r2.released("secondary"))
        self.assertTrue(r3.down("secondary") and not r3.pressed("secondary"))
        self.assertAlmostEqual(r3.held("secondary"), 0.4)
        self.assertTrue(r4.released("secondary"))
        self.assertAlmostEqual(r4.held_before("secondary"), 0.5, msg="how long it was held, at the release")
        self.assertEqual(r4.held("secondary"), 0.0)

    def test_trigger_dead_band(self):
        values = [0.0, 0.5, 0.6, 0.4, 0.3, 0.5]
        fs = frames(*[vi.frame_dict(i * 0.01, right=vi.hand_dict(grip=GRIP, trigger=v)) for i, v in enumerate(values)])
        self.assertEqual([f.hands[1].down("trigger") for f in fs], [False, False, True, True, False, False])

    def test_squeeze_dead_band(self):
        values = [0.6, 0.4, 0.3]
        fs = frames(*[vi.frame_dict(i * 0.01, left=vi.hand_dict(grip=GRIP, squeeze=v)) for i, v in enumerate(values)])
        self.assertEqual([f.hands[0].down("squeeze") for f in fs], [True, True, False])

    def test_lost_controller_lets_go(self):
        f1, f2 = frames(
            vi.frame_dict(0.0, right=vi.hand_dict(grip=GRIP, trigger=1.0)),
            vi.frame_dict(0.1, right=vi.hand_dict(active=False)),
        )
        self.assertTrue(f2.hands[1].released("trigger"))
        self.assertFalse(f2.hands[1].down("trigger"))


def joints(thumb_tip, index_tip):
    js = [(0.0, 1.0, -0.3, 0, 0, 0, 1, 0.01)] * 26
    js = list(js)
    js[1] = (0.0, 1.0, -0.2, 0, 0, 0, 1, 0.01)  # wrist, nearer the body
    js[7] = (0.0, 1.0, -0.3, 0, 0, 0, 1, 0.01)  # index knuckle, further ahead
    js[5] = thumb_tip + (0, 0, 0, 1, 0.01)
    js[10] = index_tip + (0, 0, 0, 1, 0.01)
    return js


class Hands(unittest.TestCase):
    def test_pinch_dead_band(self):
        gaps = [0.05, 0.019, 0.03, 0.036]
        fs = frames(*[vi.frame_dict(i * 0.01, left=vi.hand_dict(joints=joints((0, 1, -0.3), (g, 1, -0.3)))) for i, g in enumerate(gaps)])
        self.assertEqual([f.hands[0].down("pinch") for f in fs], [False, True, True, False])
        self.assertEqual(fs[0].hands[0].source, "hand")

    def test_hand_poses(self):
        f = vi.read(vi.frame_dict(0.0, left=vi.hand_dict(joints=joints((0, 1, -0.3), (0.01, 1, -0.3)))), None)
        h = f.hands[0]
        self.assertEqual(h.grip[0], (0.0, 1.0, -0.3))  # the palm
        from fission180 import vr_math as m

        fwd = m.forward(h.aim[1])
        self.assertAlmostEqual(fwd[2], -1.0, places=6)  # wrist to knuckle: straight ahead
        self.assertEqual(h.aim[0], (0.0, 1.0, -0.3))
        self.assertEqual(h.tip_thumb, (0, 1, -0.3))
        self.assertEqual(h.tip_index, (0.01, 1, -0.3))


class TestHook(unittest.TestCase):
    def tearDown(self):
        vi.TEST = None

    def test_override(self):
        vi.TEST = lambda d: dict(d, hands=[vi.hand_dict(), vi.hand_dict(grip=GRIP, secondary=True)])
        f = vi.read(vi.frame_dict(0.0), None)
        self.assertTrue(f.hands[1].down("secondary"))

    def test_override_failure_is_ignored(self):
        def broken(d):
            raise RuntimeError("test hook broke")

        vi.TEST = broken
        f = vi.read(vi.frame_dict(0.0), None)
        self.assertIsNone(f.hands[1].grip)


class ControllersFirst(unittest.TestCase):
    """Luca (2026-12-11): "the full control of Fission will need controllers. Thats a non
    negotiable ... hand tracking would only be used to resize and move the workspace". A runtime
    that reports hand joints while a controller is held must never make its buttons dead."""

    def test_a_held_controller_wins_over_hand_joints(self):
        d = vi.frame_dict(0.0, right=vi.hand_dict(grip=GRIP, aim=GRIP, trigger=1.0, secondary=True,
                                                  joints=joints((0, 1, -0.3), (0.01, 1, -0.3))))
        r = vi.read(d, None).hands[1]
        self.assertEqual(r.source, "controller")
        self.assertTrue(r.down("trigger") and r.down("secondary"))
        self.assertFalse(r.down("pinch"))

    def test_hands_without_a_tracked_controller(self):
        for hand in (vi.hand_dict(active=False, joints=joints((0, 1, -0.3), (0.01, 1, -0.3))),
                     vi.hand_dict(active=True, joints=joints((0, 1, -0.3), (0.01, 1, -0.3)))):  # (no grip pose)
            h = vi.read(vi.frame_dict(0.0, left=hand), None).hands[0]
            self.assertEqual(h.source, "hand")
            self.assertTrue(h.down("pinch"))


class Touch(unittest.TestCase):
    """Capacitive touch (the Quest controllers'): Hand.touched(name) from hand["touch"]; the C++
    module reports it from the full build on, so a frame without it means nothing touched."""

    def test_touched_names(self):
        d = vi.frame_dict(0.0, right=vi.hand_dict(grip=GRIP, aim=GRIP, touch=["stick", "thumbrest"]))
        r = vi.read(d, None).hands[1]
        self.assertTrue(r.touched("stick") and r.touched("thumbrest"))
        for name in ("trigger", "primary", "secondary", "nonsense"):
            self.assertFalse(r.touched(name), name)

    def test_no_touch_reported_is_not_touched(self):
        for touch in (None, {}, "junk", {"trigger": False}):
            d = vi.frame_dict(0.0, right=dict(vi.hand_dict(grip=GRIP, aim=GRIP), touch=touch))
            r = vi.read(d, None).hands[1]
            self.assertFalse(any(r.touched(n) for n in vi.TOUCH_NAMES), touch)
        self.assertFalse(vi.read(vi.frame_dict(0.0), None).hands[0].touched("trigger"))  # (no hand)

    def test_a_dict_as_the_module_gives_it(self):
        touch = {"trigger": True, "stick": False, "primary": True, "secondary": False, "thumbrest": False}
        r = vi.read(vi.frame_dict(0.0, left=vi.hand_dict(grip=GRIP, touch=touch)), None).hands[0]
        self.assertEqual([n for n in vi.TOUCH_NAMES if r.touched(n)], ["trigger", "primary"])


# -- smoothing ------------------------------------------------------------------------------------
RATE = 90.0


def _jitter_run(level, seconds=3.0, noise_m=0.0003, noise_deg=0.12, seed=7):
    """A hand held still with tracking jitter: (raw, smoothed) RMS of the position error (m)
    and of the turn error (degrees), after the first half second."""
    rnd = random.Random(seed)
    prev = None
    errs = {"raw_p": [], "out_p": [], "raw_r": [], "out_r": []}
    for i in range(int(seconds * RATE)):
        p = tuple(rnd.gauss(0.0, noise_m) for _ in range(3))
        axis = (rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))
        q = m.axis_angle(axis, math.radians(abs(rnd.gauss(0.0, noise_deg * math.sqrt(3)))))
        pose = (p[0], 1.0 + p[1], -0.3 + p[2]) + q
        prev = vi.read(vi.frame_dict(i / RATE, right=vi.hand_dict(grip=pose, aim=pose)), prev, smoothing=level)
        if i < RATE / 2:
            continue
        r = prev.hands[1]
        for key, pose_ in (("raw", r.raw_aim), ("out", r.aim)):
            errs[key + "_p"].append(m.length(m.sub(pose_[0], (0.0, 1.0, -0.3))) ** 2)
            errs[key + "_r"].append(math.degrees(2 * math.acos(min(abs(pose_[1][3]), 1.0))) ** 2)
    rms = {k: math.sqrt(sum(v) / len(v)) for k, v in errs.items()}
    return rms


def _sweep(level, speed=1.0, turn=0.0, seconds=0.6):
    """The hand moving along +X at `speed` m/s (and turning about Y at `turn` rad/s): the
    largest lag behind the true pose after 0.3 s (m, degrees)."""
    prev = None
    lag_p = lag_r = 0.0
    for i in range(int(seconds * RATE)):
        t = i / RATE
        q = m.axis_angle((0.0, 1.0, 0.0), turn * t)
        pose = (speed * t, 1.0, -0.3) + q
        prev = vi.read(vi.frame_dict(t, right=vi.hand_dict(grip=pose, aim=pose)), prev, smoothing=level)
        if t < 0.3:
            continue
        aim = prev.hands[1].aim
        lag_p = max(lag_p, m.length(m.sub(aim[0], pose[:3])))
        lag_r = max(lag_r, math.degrees(vi._angle_between(aim[1], q)))
    return lag_p, lag_r


class Smoothing(unittest.TestCase):
    """Luca (2026-12-12): the workspace jitters with the controllers, the pointer needs smoothing
    to pick points accurately. Hand.grip / aim are One Euro filtered (raw_grip / raw_aim as
    they came); a still hand is steady, a fast move barely lags."""

    def test_still_hand_jitter_removed(self):
        normal, strong = _jitter_run("normal"), _jitter_run("strong")
        for rms in (normal, strong):
            self.assertLess(rms["out_p"], 0.3 * rms["raw_p"], rms)  # 70 % of the jitter gone
            self.assertLess(rms["out_r"], 0.3 * rms["raw_r"], rms)
        self.assertLess(strong["out_p"], normal["out_p"])
        self.assertLess(strong["out_r"], normal["out_r"])

    def test_off_is_the_raw_pose(self):
        rms = _jitter_run("off")
        self.assertAlmostEqual(rms["out_p"], rms["raw_p"])
        self.assertAlmostEqual(rms["out_r"], rms["raw_r"])

    def test_fast_move_small_lag(self):
        lag_p, _ = _sweep("normal", speed=1.0)
        self.assertLess(lag_p, 0.01)  # under 1 cm behind a hand moving 1 m a second
        lag_p, _ = _sweep("strong", speed=1.0)
        self.assertLess(lag_p, 0.02)
        _, lag_r = _sweep("normal", speed=0.0, turn=2.0)
        self.assertLess(lag_r, 1.5)  # degrees, turning at 2 radians a second
        _, lag_r = _sweep("strong", speed=0.0, turn=2.0)
        self.assertLess(lag_r, 2.5)

    def test_catches_up_when_the_hand_stops(self):
        prev = None
        for i in range(60):  # a 30 cm move, then still
            x = min(i / 20.0, 1.0) * 0.3
            pose = (x, 1.0, -0.3, 0.0, 0.0, 0.0, 1.0)
            prev = vi.read(vi.frame_dict(i / RATE, right=vi.hand_dict(grip=pose, aim=pose)), prev, smoothing="strong")
        self.assertLess(abs(prev.hands[1].grip[0][0] - 0.3), 0.003)
        for i in range(60, 240):
            prev = vi.read(vi.frame_dict(i / RATE, right=vi.hand_dict(grip=pose, aim=pose)), prev, smoothing="strong")
        self.assertLess(abs(prev.hands[1].grip[0][0] - 0.3), 1e-5)

    def test_raw_poses_kept_and_first_frame_exact(self):
        pose = (0.1, 1.0, -0.3, 0.0, 0.0, 0.0, 1.0)
        f = vi.read(vi.frame_dict(0.0, right=vi.hand_dict(grip=pose, aim=pose)), None, smoothing="normal")
        r = f.hands[1]
        self.assertEqual(r.grip, ((0.1, 1.0, -0.3), (0.0, 0.0, 0.0, 1.0)))
        self.assertEqual(r.raw_grip, r.grip)
        moved = (0.12, 1.0, -0.3, 0.0, 0.0, 0.0, 1.0)
        r = vi.read(vi.frame_dict(1 / RATE, right=vi.hand_dict(grip=moved, aim=moved)), f, smoothing="normal").hands[1]
        self.assertEqual(r.raw_grip[0], (0.12, 1.0, -0.3))
        self.assertTrue(0.1 < r.grip[0][0] < 0.12, r.grip)  # on its way, not there yet

    def test_a_tracking_jump_is_not_smoothed(self):
        a = (0.0, 1.0, -0.3, 0.0, 0.0, 0.0, 1.0)
        b = (0.5, 1.0, -0.3, 0.0, 0.0, 0.0, 1.0)  # 50 cm in one frame: lost and found again
        f = vi.read(vi.frame_dict(0.0, right=vi.hand_dict(grip=a, aim=a)), None, smoothing="normal")
        r = vi.read(vi.frame_dict(1 / RATE, right=vi.hand_dict(grip=b, aim=b)), f, smoothing="normal").hands[1]
        self.assertEqual(r.grip[0], (0.5, 1.0, -0.3))
        flipped = (0.5, 1.0, -0.3) + m.axis_angle((0.0, 1.0, 0.0), math.radians(120))
        r2 = vi.read(vi.frame_dict(2 / RATE, right=vi.hand_dict(grip=flipped, aim=flipped)),
                     vi.read(vi.frame_dict(1 / RATE, right=vi.hand_dict(grip=b, aim=b)), f, smoothing="normal"),
                     smoothing="normal").hands[1]
        self.assertLess(vi._angle_between(r2.grip[1], flipped[3:]), 1e-9)

    def test_a_hand_lost_and_seen_again_starts_afresh(self):
        a = (0.0, 1.0, -0.3, 0.0, 0.0, 0.0, 1.0)
        b = (0.1, 1.0, -0.3, 0.0, 0.0, 0.0, 1.0)
        f = vi.read(vi.frame_dict(0.0, right=vi.hand_dict(grip=a, aim=a)), None, smoothing="normal")
        gone = vi.read(vi.frame_dict(1 / RATE), f, smoothing="normal")
        self.assertIsNone(gone.hands[1].grip)
        back = vi.read(vi.frame_dict(2 / RATE, right=vi.hand_dict(grip=b, aim=b)), gone, smoothing="normal")
        self.assertEqual(back.hands[1].grip[0], (0.1, 1.0, -0.3))

    def test_quaternion_sign_does_not_matter(self):
        q = m.axis_angle((0.0, 1.0, 0.0), math.radians(30))
        a = (0.0, 1.0, -0.3) + q
        b = (0.0, 1.0, -0.3) + tuple(-c for c in q)  # the same turn, written the other way
        f = vi.read(vi.frame_dict(0.0, right=vi.hand_dict(grip=a, aim=a)), None, smoothing="strong")
        r = vi.read(vi.frame_dict(1 / RATE, right=vi.hand_dict(grip=b, aim=b)), f, smoothing="strong").hands[1]
        self.assertLess(vi._angle_between(r.grip[1], q), 1e-6)

    def test_the_level(self):
        self.assertEqual(vi.clean_level("STRONG "), "strong")
        self.assertEqual(vi.clean_level("silly"), "normal")
        self.assertEqual(vi.clean_level(None), "normal")
        old = vi.SMOOTHING
        try:
            vi.SMOOTHING = "off"
            self.assertEqual(vi.smoothing_level(), "off")
            vi.SMOOTHING = None
            self.assertIn(vi.smoothing_level(), vi.SMOOTHING_LEVELS)  # (the setting, or "normal")
        finally:
            vi.SMOOTHING = old

    def test_the_setting_is_used(self):
        from fission180 import vr_settings

        old_fn, old_force = getattr(vr_settings, "smoothing", None), vi.SMOOTHING
        try:
            vi.SMOOTHING = None
            vr_settings.smoothing = lambda: "strong"
            vi._LEVEL["checked"] = None
            self.assertEqual(vi.smoothing_level(), "strong")
            vr_settings.smoothing = lambda: (_ for _ in ()).throw(RuntimeError("broken"))
            vi._LEVEL["checked"] = None
            self.assertEqual(vi.smoothing_level(), "normal")  # (a broken setting: normal)
        finally:
            if old_fn is None:
                del vr_settings.smoothing
            else:
                vr_settings.smoothing = old_fn
            vi.SMOOTHING = old_force
            vi._LEVEL["checked"] = None


if __name__ == "__main__":
    unittest.main()
