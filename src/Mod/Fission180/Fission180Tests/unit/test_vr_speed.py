# SPDX-License-Identifier: LGPL-2.1-or-later
"""How fast the Quest is asked to run (fission180/vr_speed.py)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import vr_speed  # noqa: E402


class Headset:
    def __init__(self, takes=True):
        self.takes, self.told = takes, []

    def performance(self, domain, level):
        self.told.append((domain, level))
        return self.takes

    def declare_thread(self, kind):
        self.told.append(kind)
        return self.takes


class Speed(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.xr = Headset()
        self.speed = vr_speed.Speed(self.xr, clock=lambda: self.now)
        self.speed.start()

    def test_start(self):
        self.assertEqual(self.xr.told, ["main", "renderer", ("cpu", "high")])

    def told(self):
        told, self.xr.told = self.xr.told, []
        return told

    def test_faster_while_it_computes(self):
        self.told()
        self.speed.working(True)
        self.assertEqual(self.told(), [("cpu", "boost")])
        self.now += 20
        self.speed.frame()  # (a modal dialog's pictures inside the work)
        self.assertEqual(self.told(), [])
        self.speed.working(False)
        self.speed.frame()
        self.assertEqual(self.told(), [])
        self.now += vr_speed.LINGER_S
        self.speed.frame()
        self.speed.frame()
        self.assertEqual(self.told(), [("cpu", "high")])

    def test_many_small_works_are_one_boost(self):
        self.told()
        for _ in range(10):
            self.speed.working(True)
            self.speed.working(False)
            self.now += vr_speed.LINGER_S / 2
            self.speed.frame()
        self.assertEqual(self.told(), [("cpu", "boost")])
        self.now += vr_speed.LINGER_S
        self.speed.frame()
        self.assertEqual(self.told(), [("cpu", "high")])

    def test_a_headset_without_levels_is_asked_once(self):
        xr = Headset(takes=False)
        speed = vr_speed.Speed(xr, clock=lambda: self.now)
        speed.start()
        xr.told = []
        speed.working(True)
        speed.working(False)
        self.now += 5
        speed.frame()
        self.assertEqual(xr.told, [])

    def test_a_module_from_before(self):
        speed = vr_speed.Speed(object(), clock=lambda: self.now)
        speed.start()
        speed.working(True)
        speed.working(False)
        self.now += 5
        speed.frame()


if __name__ == "__main__":
    unittest.main()
