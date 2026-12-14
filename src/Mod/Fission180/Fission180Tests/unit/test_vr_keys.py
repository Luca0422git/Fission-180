# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's keys (fission180/vr_keys.py; the audit of 2026-12-14, items 4 and 7): B on the right
controller is Esc, handed to the app once per press, just after the VR frame; the left trigger held
as Shift (ctx.shift, vr_app_core.shift_held) reaches the VR pointer's events through Fission's
shared pointer (pointer.vr_shift); VR ending lets Shift go. Never raises. Runs without FreeCAD."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import pointer as shared  # noqa: E402
from fission180 import vr_input as vi  # noqa: E402
from fission180 import vr_keys  # noqa: E402

AIM = (0.0, 1.2, -0.2, 0.0, 0.0, 0.0, 1.0)


class Driver:
    def __init__(self, fail=False):
        self.escaped = []  # the views Esc was pressed on
        self.queued = []  # what waits for the end of the frame
        self.fail = fail
        self.layer = vr_keys.Layer(escape=self._escape, later=self.queued.append)
        self.previous = None
        self.time = 0.0

    def _escape(self, view):
        if self.fail:
            raise RuntimeError("a pretend bug")
        self.escaped.append(view)

    def frame(self, shift=False, left=None, **right):
        self.time += 1.0 / 72.0
        d = vi.frame_dict(self.time, left=vi.hand_dict(grip=AIM, aim=AIM, **(left or {})),
                          right=vi.hand_dict(grip=AIM, aim=AIM, **right))
        self.previous = vi.read(d, self.previous)
        ctx = types.SimpleNamespace(frame=self.previous, view="view-1", shift=shift)
        self.layer.update(ctx)
        return ctx

    def end_of_frame(self):
        queued, self.queued[:] = list(self.queued), []
        for fn in queued:
            fn()


class BIsEscape(unittest.TestCase):
    def tearDown(self):
        shared.set_vr_shift(False)

    def test_layer(self):
        layer = vr_keys.layer(None)
        self.assertIsInstance(layer, vr_keys.Layer)
        self.assertEqual(layer.name, "keys")

    def test_one_esc_a_press_after_the_frame(self):
        drv = Driver()
        drv.frame()
        drv.frame(secondary=True)
        self.assertEqual(drv.escaped, [], "not inside the VR frame")
        drv.end_of_frame()
        self.assertEqual(drv.escaped, ["view-1"])
        drv.frame(secondary=True)
        drv.frame(secondary=True)
        drv.end_of_frame()
        self.assertEqual(drv.escaped, ["view-1"], "held: once")
        drv.frame()
        drv.frame(secondary=True)
        drv.end_of_frame()
        self.assertEqual(drv.escaped, ["view-1", "view-1"])

    def test_a_and_the_left_hands_y_are_not_esc(self):
        drv = Driver()
        drv.frame(primary=True)
        drv.frame(left={"secondary": True})
        drv.end_of_frame()
        self.assertEqual(drv.escaped, [])

    def test_a_failing_esc_never_raises(self):
        drv = Driver(fail=True)
        drv.frame(secondary=True)
        drv.end_of_frame()  # (no exception)
        drv.frame()
        drv.frame(secondary=True)
        drv.end_of_frame()

    def test_no_frame_no_hands(self):
        drv = Driver()
        drv.layer.update(types.SimpleNamespace(frame=None, view=None, shift=False))
        drv.end_of_frame()
        self.assertEqual(drv.escaped, [])


class LeftTriggerIsShift(unittest.TestCase):
    def tearDown(self):
        shared.set_vr_shift(False)

    def test_shift_reaches_the_pointers_events(self):
        drv = Driver()
        drv.frame(shift=True)
        self.assertTrue(shared.vr_shift())
        drv.frame(shift=False)
        self.assertFalse(shared.vr_shift())

    def test_vr_ending_lets_shift_go(self):
        drv = Driver()
        drv.frame(shift=True)
        drv.layer.close()
        self.assertFalse(shared.vr_shift())
        drv.layer.close()  # twice is fine

    def test_a_context_without_shift(self):
        drv = Driver()
        drv.layer.update(types.SimpleNamespace(frame=None, view=None))
        self.assertFalse(shared.vr_shift())


if __name__ == "__main__":
    unittest.main()
