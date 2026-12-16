# SPDX-License-Identifier: LGPL-2.1-or-later
"""flat_mode._headset: on Android, the activity's answer (F180_VR_HEADSET) comes first."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from fission180 import flat_mode, quest_mode_core  # noqa: E402


class HeadsetTest(unittest.TestCase):
    def test_the_activity_says_phone(self):
        with mock.patch.dict(os.environ, {"F180_VR_HEADSET": "0"}), \
                mock.patch.object(flat_mode, "_android_prop", side_effect=AssertionError("not asked")):
            self.assertIs(flat_mode._headset(quest_mode_core.ANDROID), False)

    def test_the_activity_says_headset(self):
        with mock.patch.dict(os.environ, {"F180_VR_HEADSET": "1"}):
            self.assertIs(flat_mode._headset(quest_mode_core.ANDROID), True)

    def test_without_the_activity_the_maker_decides(self):
        env = dict(os.environ)
        env.pop("F180_VR_HEADSET", None)
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(flat_mode, "_android_prop", return_value="motorola"):
            self.assertIs(flat_mode._headset(quest_mode_core.ANDROID), False)

    def test_a_phone_with_an_unknown_vr_error_is_flat(self):
        from fission180 import flat_mode_core as core

        display, _reason = core.decide(None, False, (False, "the headset's VR runtime did not answer (-2)"))
        self.assertEqual(display, core.FLAT)


if __name__ == "__main__":
    unittest.main()
