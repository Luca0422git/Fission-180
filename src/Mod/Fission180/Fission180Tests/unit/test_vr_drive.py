# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR tests' pretend controllers (Fission180Tests/gui/vr_drive.py) give their frames the
pretend headset's time, 72 frames a second, whatever the runtime's clock says: with Monado
(tools/fission180/xr_check.sh) at 7 pictures a second, vr_gui's s5_double pressed the trigger
twice 4 frames apart, 0.57 s by the real clock, slower than Qt's double-click time (0.4 s),
and the VR pointer rightly took two clicks. No FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from Fission180Tests.gui import vr_drive  # noqa: E402
from fission180 import vr_input as vi  # noqa: E402
from fission180 import vr_pointer_core as core  # noqa: E402

QT_DOUBLE_CLICK_S = 0.4


def _runtime_frames(fps, count, start=1000.0):
    """Frames as a real OpenXR runtime gives them: the real clock's time, `fps` a second."""
    return [vi.frame_dict(start + k / float(fps)) for k in range(count)]


class PretendTime(unittest.TestCase):
    def _times(self, fps):
        hands = vr_drive.Hands()
        return [vi.read(hands(d)).time for d in _runtime_frames(fps, 10)]

    def test_frames_are_72_a_second_of_pretend_time(self):
        for fps in (7, 15, 72, 90):
            times = self._times(fps)
            steps = [b - a for a, b in zip(times, times[1:])]
            for step in steps:
                self.assertAlmostEqual(step, 1.0 / 72.0, places=9, msg=(fps, steps))

    def test_starts_at_the_runtimes_time(self):
        self.assertAlmostEqual(self._times(7)[0], 1000.0)

    def test_double_trigger_click_at_any_frame_rate(self):
        """s5_double's script (2 frames down, 2 up, 2 down) is a double click at 7 pictures a
        second as at 72 (the pointer's rule: vr_pointer_core.DoubleClick, by the frame's time)."""
        for fps in (3, 7, 15, 72):
            hands = vr_drive.Hands()
            hands.then(1, right={"at": (0.2, -0.3, -0.4)})
            hands.then(2, right={"trigger": 1.0}).then(2, right={"trigger": 0.0})
            hands.then(2, right={"trigger": 1.0}).then(3, right={"trigger": 0.0})
            clicks = core.DoubleClick()
            doubles = []
            previous = None
            for d in _runtime_frames(fps, 12):
                frame = vi.read(hands(d), previous)
                if frame.hands[1].pressed("trigger"):
                    doubles.append(clicks.press(frame.time, "left", QT_DOUBLE_CLICK_S))
                previous = frame
            self.assertEqual(doubles, [False, True], fps)


if __name__ == "__main__":
    unittest.main()
