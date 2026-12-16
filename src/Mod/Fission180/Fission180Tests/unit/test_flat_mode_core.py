# SPDX-License-Identifier: LGPL-2.1-or-later
"""Flat mode's pure logic (fission180/flat_mode_core.py): the choice between flat and VR on
Android (once, never again), Android's Back key with a driven clock, a phone or a tablet. No
FreeCAD, no Qt."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import flat_mode_core as core  # noqa: E402

# what the real VR module says on Android when no OpenXR runtime is there (xr_view.cpp probe():
# xrEnumerateInstanceExtensionProperties failed with XR_ERROR_RUNTIME_UNAVAILABLE, -51)
PHONE_PROBE = (False, "the headset's VR runtime did not answer (XrResult -51)")
QUEST_PROBE = (True, "Oculus 1.0 with a headset")


class OverrideTest(unittest.TestCase):
    def test_words(self):
        for text in ("flat", "FLAT", " phone\n", "tablet", "2d", "off"):
            self.assertEqual(core.parse_choice(text), core.FLAT, text)
        for text in ("vr", "VR", "quest", "headset", "xr", "on"):
            self.assertEqual(core.parse_choice(text), core.VR, text)
        for text in ("auto", "", None, "maybe", "# flat"):
            self.assertIsNone(core.parse_choice(text), text)

    def test_comments_and_blank_lines(self):
        self.assertEqual(core.parse_choice("# how Fission opens\n\n  flat   # on my phone\n"), core.FLAT)

    def test_the_environment_wins_over_a_file(self):
        files = [("/a/display.txt", "vr")]
        self.assertEqual(core.override({core.DISPLAY_ENV: "flat"}, files), (core.FLAT, "F180_DISPLAY=flat"))

    def test_the_first_file_that_says_something(self):
        files = [("/a/display.txt", None), ("/b/display.txt", "auto"), ("/c/display.txt", "vr"),
                 ("/d/display.txt", "flat")]
        self.assertEqual(core.override({}, files), (core.VR, "/c/display.txt"))

    def test_nothing_chosen(self):
        self.assertEqual(core.override({core.DISPLAY_ENV: "auto"}, [("/a", None)]), (None, ""))

    def test_the_folders_looked_in(self):
        environ = {"F180_RESULTS_DIR": "/sdcard/r", "F180_USER": "/data/u", "F180_FILES": ""}
        self.assertEqual(core.settings_paths(environ),
                         [os.path.join("/sdcard/r", "display.txt"), os.path.join("/data/u", "display.txt")])


class DeviceTest(unittest.TestCase):
    def test_a_quest(self):
        self.assertTrue(core.headset_maker("Oculus", "oculus"))
        self.assertTrue(core.headset_maker("", "Meta"))

    def test_a_phone(self):
        self.assertFalse(core.headset_maker("samsung", "samsung"))
        self.assertFalse(core.headset_maker("Google", ""))

    def test_nothing_said(self):
        self.assertIsNone(core.headset_maker("", None))

    def test_no_runtime_words(self):
        self.assertTrue(core.no_runtime(PHONE_PROBE[1]))
        self.assertTrue(core.no_runtime("no VR runtime on this device (XR_ERROR_RUNTIME_UNAVAILABLE)"))
        self.assertTrue(core.no_runtime("the OpenXR loader would not start (xrInitializeLoaderKHR: XrResult -2)"))
        self.assertTrue(core.no_runtime(core.PRETEND_PHONE))
        self.assertFalse(core.no_runtime("no headset connected to Oculus (XR_ERROR_FORM_FACTOR_UNAVAILABLE)"))
        self.assertFalse(core.no_runtime(""))


class DecideTest(unittest.TestCase):
    def test_a_quest_is_never_asked_anything_new(self):
        self.assertFalse(core.needs_probe(None, True))
        self.assertEqual(core.decide(None, True, None)[0], core.VR)

    def test_a_phone_with_no_runtime_is_flat(self):
        self.assertTrue(core.needs_probe(None, False))
        display, reason = core.decide(None, False, PHONE_PROBE)
        self.assertEqual(display, core.FLAT)
        self.assertIn("XrResult -51", reason)

    def test_an_unknown_device_with_no_runtime_is_flat(self):
        self.assertTrue(core.needs_probe(None, None))
        self.assertEqual(core.decide(None, None, PHONE_PROBE)[0], core.FLAT)

    def test_an_unknown_device_whose_runtime_is_not_ready_stays_vr(self):
        self.assertEqual(core.decide(None, None, (False, "no headset connected to Oculus"))[0], core.VR)

    def test_a_phone_whose_vr_fails_for_any_reason_is_flat(self):
        self.assertEqual(core.decide(None, False, (False, "no headset connected"))[0], core.FLAT)

    def test_a_runtime_that_answers_is_vr(self):
        self.assertEqual(core.decide(None, None, QUEST_PROBE)[0], core.VR)
        self.assertEqual(core.decide(None, False, QUEST_PROBE)[0], core.VR)  # (a Pico, an Android XR set)

    def test_no_vr_module_is_flat(self):
        self.assertEqual(core.decide(None, False, None)[0], core.FLAT)
        self.assertEqual(core.decide(None, None, None)[0], core.FLAT)

    def test_a_person_s_choice_wins(self):
        self.assertFalse(core.needs_probe(core.FLAT, None))
        self.assertFalse(core.needs_probe(core.VR, False))
        self.assertEqual(core.decide(core.FLAT, True, QUEST_PROBE, "F180_DISPLAY=flat"),
                         (core.FLAT, "flat was chosen (F180_DISPLAY=flat)"))
        self.assertEqual(core.decide(core.VR, False, PHONE_PROBE, "/sdcard/r/display.txt")[0], core.VR)

    def test_the_start_up_line(self):
        self.assertIn("Flat mode:", core.describe(core.FLAT, "x"))
        self.assertIn("not used", core.describe(core.VR, "x"))


class BackKeyTest(unittest.TestCase):
    def test_esc_order(self):
        back = core.BackKey()
        self.assertEqual(back.press(0.0, popup=True, dialog=True, busy=True), core.CLOSE_POPUP)
        self.assertEqual(back.press(0.1, dialog=True, busy=True), core.CLOSE_DIALOG)
        self.assertEqual(back.press(0.2, busy=True), core.ESCAPE)

    def test_nothing_open_asks_twice_before_quitting(self):
        back = core.BackKey(window_s=2.5)
        self.assertEqual(back.press(10.0), core.HINT_QUIT)
        self.assertEqual(back.press(11.0), core.QUIT)
        self.assertEqual(back.press(11.5), core.HINT_QUIT)  # (after a quit asked: start again)

    def test_a_second_press_too_late_only_says_it_again(self):
        back = core.BackKey(window_s=2.5)
        self.assertEqual(back.press(0.0), core.HINT_QUIT)
        self.assertEqual(back.press(3.0), core.HINT_QUIT)
        self.assertEqual(back.press(5.4), core.QUIT)

    def test_closing_something_in_between_does_not_quit(self):
        back = core.BackKey()
        self.assertEqual(back.press(0.0), core.HINT_QUIT)
        self.assertEqual(back.press(0.5, dialog=True), core.CLOSE_DIALOG)
        self.assertEqual(back.press(1.0), core.HINT_QUIT)

    def test_presses_are_kept(self):
        back = core.BackKey()
        for i in range(60):
            back.press(i * 10.0)
        self.assertEqual(len(back.presses), 50)


class ScreenKindTest(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(core.screen_kind(873, 393), "phone")  # (a 6.5 inch phone in landscape)
        self.assertEqual(core.screen_kind(1280, 800), "tablet")
        self.assertEqual(core.screen_kind(0, 0), "phone")


class WordsTest(unittest.TestCase):
    def test_quest_words_become_a_phone_s(self):
        from fission180 import quest_mode_core

        for what in quest_mode_core.NO_PICTURES:
            text = core.flat_words(quest_mode_core.no_pictures(what))
            self.assertNotIn("Quest", text, what)
            self.assertNotIn("VR", text, what)

    def test_what_a_person_reads_is_plain(self):
        """Capture Image's message on a phone said "one OpenGL context draws the design: the 3D
        view's" (a phone-size test pass): a person reads what cannot be done here and what to do
        instead, without the graphics words; the log and the AI keep the reason."""
        from fission180 import quest_mode_core

        error_words = ("error", "exception", "traceback", "failed", "invalid")  # (test_quest_mode_core)
        for what in core.FLAT_PLAIN:
            self.assertIn(what, quest_mode_core.NO_PICTURES)
            text = core.flat_sentence(what, quest_mode_core.no_pictures(what))
            self.assertEqual(text, core.FLAT_PLAIN[what])
            self.assertIn("phone or tablet", text, what)
            self.assertIn("computer", text, what)  # (what to do instead)
            for word in ("OpenGL", "context", "Quest", "VR", "Coin", "render", "%s"):
                self.assertNotIn(word, text, what)
            self.assertFalse(any(word in text.lower() for word in error_words), (what, text))
        capture = core.flat_sentence("capture", quest_mode_core.no_pictures("capture"))
        self.assertTrue(capture.startswith("Capture Image does not work on a phone or tablet"), capture)
        self.assertIn("screenshot", capture)
        # the rest (the AI's screenshot, the report's lines) keep the reason, in a phone's words
        ai = core.flat_sentence("ai_screenshot", quest_mode_core.no_pictures("ai_screenshot"))
        self.assertEqual(ai, core.flat_words(quest_mode_core.no_pictures("ai_screenshot")))
        self.assertIn("renderer software", ai)


if __name__ == "__main__":
    unittest.main()
