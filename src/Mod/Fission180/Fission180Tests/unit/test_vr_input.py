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


class Fit(unittest.TestCase):
    """vr_input.FIT: the drawn controllers (and everything on them: the laser, the palette) where
    the real ones are (Virtual Desktop reports them ~2 cm down the handle: Luca, 2026-12-13)."""

    def tearDown(self):
        vi.FIT = (0.0, 0.0, 0.0)

    def _read(self, **kw):
        turned = m.axis_angle((1, 0, 0), math.radians(90))  # (grip -Z turned to the room's +Y)
        grip = (0.1, 1.0, -0.3) + tuple(turned)
        aim = (0.1, 1.05, -0.35) + tuple(turned)
        d = vi.frame_dict(1.0, left=vi.hand_dict(grip=grip, aim=aim), right=vi.hand_dict(grip=grip, aim=aim), **kw)
        return vi.read(d, None), turned

    def test_none_by_default(self):
        f, _q = self._read()
        self.assertEqual(f.hands[1].grip[0], (0.1, 1.0, -0.3))

    def test_grip_and_aim_move_together(self):
        vi.FIT = (0.0, 0.0, -0.02)  # 2 cm up the handle
        f, q = self._read()
        r = f.hands[1]
        for got, was in ((r.grip[0], (0.1, 1.0, -0.3)), (r.aim[0], (0.1, 1.05, -0.35))):
            for a, b in zip(got, (was[0], was[1] + 0.02, was[2])):  # (-Z turned to +Y: up 2 cm)
                self.assertAlmostEqual(a, b)
        self.assertEqual(r.grip[1], tuple(q))  # (turned no differently)

    def test_left_is_the_mirror(self):
        vi.FIT = (0.01, 0.0, 0.0)  # 1 cm to the right of the right hand's grip
        f, _q = self._read()
        self.assertAlmostEqual(f.hands[1].grip[0][0], 0.11)
        self.assertAlmostEqual(f.hands[0].grip[0][0], 0.09)

    def test_tracked_hands_untouched(self):
        vi.FIT = (0.0, 0.0, -0.02)
        joints = [(0.0, 1.0, -0.3, 0, 0, 0, 1, 0.01)] * 26
        f = vi.read(vi.frame_dict(1.0, right=vi.hand_dict(joints=joints)), None)
        self.assertEqual(f.hands[1].source, "hand")
        plain = vi.FIT
        vi.FIT = (0.0, 0.0, 0.0)
        g = vi.read(vi.frame_dict(1.0, right=vi.hand_dict(joints=joints)), None)
        vi.FIT = plain
        self.assertEqual(f.hands[1].grip, g.hands[1].grip)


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


# -- the poses ------------------------------------------------------------------------------------
class Poses(unittest.TestCase):
    """Luca (2026-12-13): "Instead of the controllers being smoothed, the workspace should lag
    behind the movement of the controller": the poses are the headset's own, frame after frame
    (the drawn controllers are exactly where the hands are); the weight is on what follows them
    (vr_math.WorldGrab, vr_math.WeightedDirection)."""

    def test_the_headsets_poses_exactly(self):
        rnd = random.Random(7)
        prev = None
        for i in range(90):
            p = (0.1 + rnd.gauss(0.0, 0.0003), 1.0 + rnd.gauss(0.0, 0.0003), -0.3 + 0.01 * i)
            q = m.qnormalized((rnd.gauss(0, 0.01), rnd.gauss(0, 0.01), rnd.gauss(0, 0.01), 1.0))
            grip, aim = p + q, (p[0], p[1] + 0.02, p[2] - 0.05) + q
            prev = vi.read(vi.frame_dict(i / 90.0, right=vi.hand_dict(grip=grip, aim=aim)), prev)
            r = prev.hands[1]
            self.assertEqual(r.grip, m.pose_from7(grip))
            self.assertEqual(r.aim, m.pose_from7(aim))


if __name__ == "__main__":
    unittest.main()
