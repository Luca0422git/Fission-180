# SPDX-License-Identifier: LGPL-2.1-or-later
"""Whole mechanisms (fission180/mechanism_core.py) against places worked out by hand: numpy
only, no FreeCAD."""

import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import mechanism_core as mc  # noqa: E402

DOWN = (0.0, 0.0, -1.0)


def at(x, y, angle=0.0, z=0.0):
    return mc.frame((x, y, z), mc.turn_z(math.radians(angle)))


def seen(mech, body, point):
    """Where the point of `body` that started at `point` is now."""
    p = np.append(np.asarray(point, float), 1.0)
    return (mech.pose(body) @ mc.inverse(mech.start_poses[body]) @ p)[:3]


def pull(mech, body, point, x, y, free=None):
    return mech.go(mech.grab(body, point, (x, y, 100.0), DOWN), free)


def heading(mech, body):
    p = mech.pose(body)
    return math.degrees(math.atan2(p[1, 0], p[0, 0]))


def apart(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def pin(name, a, b, poses, point, **more):
    """A hinge about Z at `point` between bodies a and b, reading 0 as they stand."""
    f = at(*point)
    return mc.Joint(name, "revolute", a, b, mc.inverse(poses[a]) @ f, mc.inverse(poses[b]) @ f, **more)


def rail(name, a, b, poses, point, angle=0.0, kind="slider", **more):
    """A slider along the direction `angle` in the XY plane."""
    t = math.radians(angle)
    z = np.array([math.cos(t), math.sin(t), 0.0])
    x = np.array([0.0, 0.0, 1.0])
    f = mc.frame((point[0], point[1], 0.0), np.array([x, np.cross(z, x), z]).T)
    return mc.Joint(name, kind, a, b, mc.inverse(poses[a]) @ f, mc.inverse(poses[b]) @ f, **more)


def four_bar(ground, crank, rod, rocker, turned, **more):
    t = math.radians(turned)
    p = np.array([crank * math.cos(t), crank * math.sin(t)])
    d = np.array([ground, 0.0]) - p
    far = float(np.linalg.norm(d))
    u = d / far
    along = (rod**2 - rocker**2 + far**2) / (2 * far)
    q = p + u * along + np.array([-u[1], u[0]]) * math.sqrt(max(0.0, rod**2 - along**2))
    poses = {"base": np.eye(4), "crank": at(0, 0, turned), "rod": at(*p)}
    poses["rocker"] = at(ground, 0, math.degrees(math.atan2(q[1], q[0] - ground)))
    hinges = [
        pin("crank", "crank", "base", poses, (0, 0), **more),
        pin("knee", "rod", "crank", poses, p),
        pin("wrist", "rocker", "rod", poses, q),
        pin("rocker", "rocker", "base", poses, (ground, 0)),
    ]
    return mc.Mechanism(poses, "base", hinges), p, q


def arm(count=6, step=30.0, limit=None, **more):
    poses, hinges = {0: np.eye(4)}, []
    p, angle = np.zeros(2), 90.0
    for i in range(count):
        poses[i + 1] = at(p[0], p[1], angle)
        limits = {"angle": (-limit, limit)} if limit else None
        hinges.append(pin(str(i), i + 1, i, poses, p, limits=limits))
        t = math.radians(angle)
        p = p + step * np.array([math.cos(t), math.sin(t)])
        angle -= 20.0
    return mc.Mechanism(poses, 0, hinges, **more), p


class FourBar(unittest.TestCase):
    def test_crank_goes_round_and_counts_its_turns(self):
        mech, p, _q = four_bar(60, 20, 50, 40, 60)
        self.assertEqual(mech.freedoms("rocker"), 1)
        for angle in range(60, 60 + 721, 15):
            t = math.radians(angle)
            pull(mech, "crank", (p[0], p[1], 0), 35 * math.cos(t), 35 * math.sin(t))
            self.assertAlmostEqual(mech.value("crank", "angle"), angle - 60, places=2)

    def test_rocker_stops_at_its_reach_and_goes_back(self):
        # cosine rule at the two places where crank and rod lie in line (50 - 20, 50 + 20):
        # cos = (60^2 + 40^2 - L^2) / (2 * 60 * 40) -> 26.39 and 86.42 degrees from the base
        ends = [180 - math.degrees(math.acos((5200 - far**2) / 4800)) for far in (30, 70)]
        mech, _p, q = four_bar(60, 20, 50, 40, 60)
        first = heading(mech, "rocker")
        for angle, want in ((60, ends[1]), (-60, ends[1]), (120, 120), (175, ends[0]), (first, first)):
            t = math.radians(angle)
            pull(mech, "rocker", (q[0], q[1], 0), 60 + 40 * math.cos(t), 40 * math.sin(t))
            self.assertLess(apart(heading(mech, "rocker"), want), 0.05, angle)
        self.assertLess(apart(heading(mech, "crank"), 60), 0.1)

    def test_parallelogram_stays_one(self):
        mech, p, _q = four_bar(60, 40, 60, 40, 60)
        for angle in range(60, 60 + 721, 7):
            t = math.radians(angle)
            pull(mech, "crank", (p[0], p[1], 0), 40 * math.cos(t), 40 * math.sin(t))
            self.assertLess(apart(heading(mech, "crank"), heading(mech, "rocker")), 0.01)
            self.assertLess(apart(heading(mech, "crank"), angle), 0.01)

    def test_drive_to_a_value(self):
        mech, _p, _q = four_bar(60, 20, 50, 40, 60)
        self.assertEqual(mech.go(mech.at_values([("crank", "angle", 200.0)])), "there")
        self.assertAlmostEqual(mech.value("crank", "angle"), 200.0, places=4)
        self.assertLess(apart(heading(mech, "crank"), 260.0), 0.001)

    def test_a_limit_inside_the_loop_stops_it(self):
        mech, _p, _q = four_bar(60, 20, 50, 40, 60, limits={"angle": (-30.0, 45.0)})
        self.assertEqual(mech.go(mech.at_values([("crank", "angle", 90.0)])), "end")
        self.assertAlmostEqual(mech.value("crank", "angle"), 45.0, places=4)

    def test_a_locked_joint_holds_the_loop(self):
        mech, p, _q = four_bar(60, 20, 50, 40, 60)
        self.assertEqual(mech.freedoms("rod"), 1)
        mech, p, _q = four_bar(60, 20, 50, 40, 60, locked=True)
        self.assertEqual(mech.freedoms("rod"), 0)
        pull(mech, "crank", (p[0], p[1], 0), -30, 10)
        self.assertLess(apart(heading(mech, "crank"), 60), 1e-6)


class Arm(unittest.TestCase):
    def test_the_hand_stays_under_the_pointer(self):
        mech, tip = arm()
        for x, y in ((130, 90), (0, 170), (50, 100), (-60, 20), tip):
            pull(mech, 6, (*tip, 0), x, y)
            got = seen(mech, 6, (*tip, 0))
            self.assertLess(math.hypot(got[0] - x, got[1] - y), 1e-3)
        for i in range(6):  # back at the start it stands as it did
            self.assertAlmostEqual(mech.value(str(i), "angle"), 0.0, places=2)

    def test_out_of_reach_it_stretches(self):
        mech, tip = arm()
        pull(mech, 6, (*tip, 0), 500, 300)
        self.assertGreater(np.linalg.norm(seen(mech, 6, (*tip, 0))), 179.5)

    def test_limits_hold(self):
        mech, tip = arm(limit=15.0)
        for x, y in ((300, -300), (-200, 100), (0, 0)):
            pull(mech, 6, (*tip, 0), x, y)
            for i in range(6):
                self.assertLessEqual(abs(mech.value(str(i), "angle")), 15.0 + 1e-6)

    def test_what_is_in_the_way_stops_it(self):
        mech, tip = arm()
        self.assertEqual(
            pull(mech, 6, (*tip, 0), 150, 90, lambda poses: poses[6][0, 3] < 105.0), "blocked"
        )
        self.assertAlmostEqual(mech.pose(6)[0, 3], 105.0, delta=0.05)


class Others(unittest.TestCase):
    def crank_slider(self, turned):
        t = math.radians(turned)
        p = np.array([20 * math.cos(t), 20 * math.sin(t)])
        x = p[0] + math.sqrt(2500 - p[1] ** 2)
        poses = {"base": np.eye(4), "crank": at(0, 0), "rod": at(*p), "block": at(x, 0)}
        made = [
            pin("a", "crank", "base", poses, (0, 0)),
            pin("b", "rod", "crank", poses, p),
            pin("c", "block", "rod", poses, (x, 0)),
            rail("d", "block", "base", poses, (x, 0)),
        ]
        return mc.Mechanism(poses, "base", made), x

    def test_piston_from_the_end_of_its_stroke(self):
        mech, x = self.crank_slider(0.0)
        pull(mech, "block", (x, 0, 0), 55, 0)
        self.assertAlmostEqual(mech.pose("block")[0, 3], 55.0, places=3)
        pull(mech, "block", (x, 0, 0), 500, 0)
        self.assertAlmostEqual(mech.pose("block")[0, 3], 70.0, places=2)

    def test_motion_link_drags_the_other(self):
        poses = {"base": np.eye(4), "arm": at(0, 0), "wheel": at(40, 0), "rack": at(0, -30)}
        made = [
            pin("arm", "arm", "base", poses, (0, 0)),
            pin("wheel", "wheel", "arm", poses, (40, 0)),
            rail("rack", "rack", "base", poses, (0, -30), limits={"slide": (-5.0, 5.0)}),
        ]
        mech = mc.Mechanism(
            poses, "base", made, [mc.Link("wheel", "angle", "rack", "slide", 0.1, 0.0)]
        )
        pull(mech, "wheel", (55, 0, 0), 30, 45)
        self.assertAlmostEqual(
            mech.value("rack", "slide"), 0.1 * mech.value("wheel", "angle"), places=5
        )
        self.assertLessEqual(abs(mech.value("rack", "slide")), 5.0 + 1e-6)
        self.assertGreater(abs(mech.value("rack", "slide")), 0.5)

    def test_upside_down_is_never_as_good_as_right(self):
        """A joint whose axes point against each other exactly is as far from holding as can be."""
        up, down = mc.frame(), mc.frame(rot=np.diag([1.0, -1.0, -1.0]))
        mech = mc.Mechanism(
            {"base": up, "bar": up}, "base", [mc.Joint("j", "slider", "bar", "base", up, up)]
        )
        rest, _rows = mech._held_by(mc.Joint("k", "revolute", "bar", "base", down, up), mech.state)
        self.assertGreater(max(abs(r) for r in rest), mech.size)

    def test_ball_and_planar(self):
        poses = {"base": np.eye(4), "plate": at(10, 0), "stick": at(20, 0)}
        flat = mc.Joint("flat", "planar", "plate", "base", np.eye(4), at(10, 0))
        ball = mc.Joint("ball", "ball", "stick", "plate", np.eye(4), at(10, 0))
        mech = mc.Mechanism(poses, "base", [flat, ball])
        self.assertEqual(mech.freedoms("stick"), 5)  # (up and down it cannot go)
        pull(mech, "stick", (35, 0, 0), 30, 40)
        got = seen(mech, "stick", (35, 0, 0))
        self.assertLess(math.hypot(got[0] - 30, got[1] - 40), 0.01)
        self.assertAlmostEqual(mech.pose("plate")[2, 3], 0.0, places=9)
        hub = mech.pose("stick")[:3, 3] - (mech.pose("plate") @ at(10, 0))[:3, 3]
        self.assertLess(np.linalg.norm(hub), 1e-9)


if __name__ == "__main__":
    unittest.main()
