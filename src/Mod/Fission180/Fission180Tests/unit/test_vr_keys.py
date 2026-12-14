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
    def __init__(self, fail=False, popup=False):
        self.escaped = []  # the views Esc was pressed on
        self.queued = []  # what waits for the end of the frame
        self.fail = fail
        self.popup = popup  # a Qt pop-up open
        self.layer = vr_keys.Layer(escape=self._escape, later=self.queued.append, popup=lambda: self.popup)
        self.previous = None
        self.time = 0.0

    def _escape(self, view):
        if self.fail:
            raise RuntimeError("a pretend bug")
        self.escaped.append(view)

    def frame(self, shift=False, left=None, panel=None, **right):
        self.time += 1.0 / 72.0
        d = vi.frame_dict(self.time, left=vi.hand_dict(grip=AIM, aim=AIM, **(left or {})),
                          right=vi.hand_dict(grip=AIM, aim=AIM, **right))
        self.previous = vi.read(d, self.previous)
        ctx = types.SimpleNamespace(frame=self.previous, view="view-1", shift=shift)
        if panel is not None:
            ctx.open_panel = panel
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


class Panel:
    """vr_view.OpenPanel as the layers see it: name, back(name) (its owner steps back inside it:
    True) and close()."""

    def __init__(self, name, steps=0):
        self.name = name
        self.steps = steps
        self.asked = []

    def back(self, name=None):
        self.asked.append(name)
        if self.steps > 0:
            self.steps -= 1
            return True
        return False

    def __bool__(self):
        return self.name is not None


class BWithAPanelOpen(unittest.TestCase):
    """The review of round 4: with the ≡ menu, the Y palette (its pin menu too) or the X panel open,
    B steps back out of it as the left trigger does and sends no Esc (on the desktop Esc with a
    menu open only closes the menu: the tool running and the selection stay)."""

    def test_the_panel_closes_and_no_esc(self):
        drv = Driver()
        panel = Panel("menu")
        drv.frame(panel=panel)
        drv.frame(panel=panel, secondary=True)
        drv.end_of_frame()
        self.assertEqual(drv.escaped, [])
        self.assertIsNone(panel.name)
        self.assertEqual(panel.asked, ["menu"])
        drv.frame(panel=panel)
        drv.frame(panel=panel, secondary=True)
        drv.end_of_frame()
        self.assertEqual(drv.escaped, ["view-1"], "nothing open: B is Esc again")

    def test_its_owner_steps_back_first(self):
        drv = Driver()
        panel = Panel("y", steps=1)  # (a pin menu open, or a group fanned out)
        drv.frame(panel=panel, secondary=True)
        drv.end_of_frame()
        self.assertEqual((panel.name, drv.escaped), ("y", []))
        drv.frame(panel=panel)
        drv.frame(panel=panel, secondary=True)
        drv.end_of_frame()
        self.assertEqual((panel.name, drv.escaped), (None, []))
        self.assertEqual(panel.asked, ["y", "y"])

    def test_held_steps_back_once(self):
        drv = Driver()
        panel = Panel("y", steps=5)
        for _ in range(4):
            drv.frame(panel=panel, secondary=True)
        drv.end_of_frame()
        self.assertEqual(panel.asked, ["y"])

    def test_a_qt_pop_up_over_the_panel_gets_esc(self):
        drv = Driver(popup=True)
        panel = Panel("x")
        drv.frame(panel=panel, secondary=True)
        drv.end_of_frame()
        self.assertEqual((panel.name, panel.asked, drv.escaped), ("x", [], ["view-1"]))

    def test_a_plain_name_and_a_closed_panel(self):
        drv = Driver()
        ctx = drv.frame(panel="x", secondary=True)
        drv.end_of_frame()
        self.assertEqual((ctx.open_panel, drv.escaped), (None, []))
        drv.frame(panel=Panel(None))
        drv.frame(panel=Panel(None), secondary=True)
        drv.end_of_frame()
        self.assertEqual(drv.escaped, ["view-1"])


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
