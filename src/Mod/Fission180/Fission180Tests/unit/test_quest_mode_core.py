# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission's Quest mode (fission180/quest_mode_core.py): when it is on (Android, or a PC test that
asks for it), what it changes at start, when VR is started again, and what it says when a way
out of VR is refused. Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import quest_mode_core as core  # noqa: E402


class Android:
    """A stand-in for the sys module of a CPython built for Android."""

    def __init__(self, level=34):
        self.level = level

    def getandroidapilevel(self):
        return self.level


class PC:
    """A stand-in for the sys module on a PC (no getandroidapilevel)."""


class Broken:
    def getandroidapilevel(self):
        raise RuntimeError("no")


class ModeTest(unittest.TestCase):
    def test_a_pc_is_not_the_quest(self):
        self.assertIsNone(core.mode({}, PC()))
        self.assertIsNone(core.android_api_level(PC()))

    def test_android_is_the_quest_whatever_the_environment(self):
        self.assertEqual(core.mode({}, Android()), core.ANDROID)
        self.assertEqual(core.mode({core.TEST_ENV: "0"}, Android()), core.ANDROID)
        self.assertEqual(core.android_api_level(Android(34)), 34)

    def test_android_detection_never_raises(self):
        self.assertEqual(core.android_api_level(Broken()), 0)
        self.assertEqual(core.mode({}, Broken()), core.ANDROID)
        self.assertIn("?", core.describe(core.ANDROID, Broken()))

    def test_this_python_is_not_android(self):
        # (the unit tests run on a PC: sys.platform is "linux" there and on Android alike)
        self.assertFalse(hasattr(sys, "getandroidapilevel"))
        self.assertIsNone(core.mode({}))

    def test_the_test_switch(self):
        for value in ("1", "true", "YES", " on ", "real"):
            self.assertEqual(core.mode({core.TEST_ENV: value}, PC()), core.TEST, value)
        for value in ("fake", "Pretend"):
            self.assertEqual(core.mode({core.TEST_ENV: value}, PC()), core.TEST_FAKE, value)
        for value in ("", "0", "no", "off", "maybe"):
            self.assertIsNone(core.mode({core.TEST_ENV: value}, PC()), value)
        self.assertEqual(core.TEST_ENV, "FISSION180_TEST_QUEST_MODE")

    def test_describe(self):
        self.assertEqual(core.describe(core.ANDROID, Android(34)), "the Quest (Android API 34)")
        self.assertIn("=1", core.describe(core.TEST))
        self.assertIn("=fake", core.describe(core.TEST_FAKE))
        self.assertEqual(core.describe(None), "off")


class StartUpTest(unittest.TestCase):
    def test_bim_and_draft_start_up_code_is_skipped(self):
        # (Tux's InitGui.py imports BIM's 38 MB icon module: skipped too)
        self.assertEqual(core.SKIPPED_GUI_ADDONS, ("BIM", "Draft", "Tux"))
        self.assertEqual(core.disabled_addons(""), "BIM;Draft;Tux")
        self.assertEqual(core.disabled_addons(None), "BIM;Draft;Tux")

    def test_disabled_addons_keeps_what_was_there_once(self):
        self.assertEqual(core.disabled_addons("Robot"), "Robot;BIM;Draft;Tux")
        self.assertEqual(core.disabled_addons("Draft;Robot;"), "Draft;Robot;BIM;Tux")
        self.assertEqual(core.disabled_addons(" BIM ; ;Tux;Draft"), "BIM;Tux;Draft")
        self.assertEqual(core.disabled_addons("X", add=()), "X")

    def test_environment_defaults_never_override_the_launcher(self):
        self.assertEqual(core.env_to_set({}), [("OPENBLAS_NUM_THREADS", "1")])
        self.assertEqual(core.env_to_set({"OPENBLAS_NUM_THREADS": "2"}), [])
        self.assertEqual(core.env_to_set({"OPENBLAS_NUM_THREADS": " "}), [("OPENBLAS_NUM_THREADS", "1")])

    def test_cache_chars(self):
        cache = {
            "a.py": (10, 0.0, ["abc\n", "de\n"], "a.py"),
            "b.py": (5, 0.0, ["12345"], "b.py"),
            "lazy": (lambda: None,),
            "odd": None,
        }
        self.assertEqual(core.cache_chars(cache), 4 + 3 + 5)
        self.assertEqual(core.cache_chars({}), 0)


class RestartsTest(unittest.TestCase):
    def test_a_first_start_is_due_at_once(self):
        r = core.Restarts()
        self.assertTrue(r.due(0.0))
        self.assertEqual(r.delay(), 0.0)

    def test_failures_back_off_and_repeat_the_last_delay(self):
        r = core.Restarts(delays=(0.0, 1.0, 2.0, 4.0))
        now = 100.0
        waits = []
        for _ in range(6):
            r.failed(now, "no runtime")
            waits.append(r.next_at - now)
            self.assertFalse(r.due(now + waits[-1] - 0.01) if waits[-1] > 0 else False)
            now = r.next_at
            self.assertTrue(r.due(now))
        self.assertEqual(waits, [0.0, 1.0, 2.0, 4.0, 4.0, 4.0])

    def test_a_failure_is_told_once(self):
        r = core.Restarts()
        self.assertTrue(r.failed(0.0, "no runtime"))
        self.assertFalse(r.failed(1.0, "no runtime"))
        self.assertTrue(r.failed(2.0, "no OpenGL"))

    def test_running_is_not_due(self):
        r = core.Restarts()
        r.started(5.0)
        self.assertFalse(r.due(1000.0))
        self.assertEqual(r.starts, 1)

    def test_a_long_session_that_ends_starts_again_at_once(self):
        r = core.Restarts()
        r.failed(0.0, "x")
        r.failed(1.0, "x")
        r.started(10.0)
        r.ended(10.0 + core.RESET_AFTER_S)
        self.assertEqual(r.failures, 0)
        self.assertTrue(r.due(10.0 + core.RESET_AFTER_S))
        self.assertTrue(r.failed(80.0, "x"))  # (told again after a good run)

    def test_a_short_session_that_ends_backs_off(self):
        r = core.Restarts(delays=(0.0, 1.0, 2.0))
        r.started(0.0)
        r.ended(0.5)  # 1st in a row: at once
        self.assertTrue(r.due(0.5))
        r.started(0.5)
        r.ended(1.0)  # 2nd: a second later (no fast start / end loop)
        self.assertFalse(r.due(1.5))
        self.assertTrue(r.due(2.0))
        self.assertEqual(r.ends, 2)


class ExitsTest(unittest.TestCase):
    def test_each_way_out_is_named(self):
        for why in ("toggle", "close", "escape"):
            text = core.exit_refused(why)
            self.assertIn(core.EXITS[why], text)
            self.assertIn("VR is the only screen", text)
            self.assertTrue(text.startswith("Quest: "))

    def test_an_unknown_way_out(self):
        self.assertIn("something", core.exit_refused("something"))


if __name__ == "__main__":
    unittest.main()
