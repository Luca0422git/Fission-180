# SPDX-License-Identifier: LGPL-2.1-or-later
"""quest_android.window_up: on a phone, Fission's flat window replaces the status screen for good."""
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from fission180 import quest_android  # noqa: E402


class WindowUpTest(unittest.TestCase):
    def setUp(self):
        self.sent = []
        quest_android.BRIDGE = lambda text: self.sent.append(text) or True
        self.saved = {k: os.environ.get(k) for k in ("F180_VR_HEADSET", "F180_RESULTS_DIR")}
        os.environ["F180_VR_HEADSET"] = "0"  # (the activity found no VR: a phone)
        os.environ.pop("F180_RESULTS_DIR", None)
        quest_android.STATE.update({"screen": None, "sent": None, "shown": [], "bridge": None,
                                    "notices": [], "told": False, "warned": set()})
        quest_android.STATE.pop("window_up", None)

    def tearDown(self):
        quest_android.BRIDGE = None
        quest_android.STATE.pop("window_up", None)
        for key, value in self.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_the_screen_goes_and_stays_away(self):
        quest_android.step("Fission")
        self.assertTrue(self.sent and self.sent[-1], self.sent)  # (a phone: the screen shows the start)
        self.assertEqual(quest_android.window_up(), "test")
        self.assertEqual(self.sent[-1], "")
        count = len(self.sent)
        quest_android.step("Quest mode")  # (a late start step must not bring it back over the window)
        self.assertEqual(len(self.sent), count)


if __name__ == "__main__":
    unittest.main()
