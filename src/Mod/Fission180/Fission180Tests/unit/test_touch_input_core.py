# SPDX-License-Identifier: LGPL-2.1-or-later
"""Touch on a phone or tablet in flat mode (fission180/touch_input_core.py): sizes in
millimetres of the screen, the gestures with a phone's limits (touch_core.Tracker, timed by a
driven clock), which scroll areas scroll under a finger. Runs without FreeCAD."""

import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import touch_core as tc  # noqa: E402
from fission180 import touch_input_core as core  # noqa: E402

PHONE_DPI, PHONE_RATIO = 420.0, 2.625  # a typical phone: 160 logical dpi, 6.3 px per mm
TABLET_DPI, TABLET_RATIO = 264.0, 2.0


def kinds(actions):
    return [a[0] for a in actions]


class Driven:
    """A gesture fed to a Tracker at the times of a driven clock (touch_input_core.Clock)."""

    def __init__(self, limits):
        self.clock = core.Clock(source=lambda: 1000.0)
        self.clock.drive(10.0)
        self.tracker = tc.Tracker(limits=limits)
        self.out = []

    def begin(self, points):
        self.out += self.tracker.begin(self.clock.now(), points)

    def update(self, points, dt=0.02):
        self.clock.advance(dt)
        self.out += self.tracker.update(self.clock.now(), points)

    def end(self, dt=0.02):
        self.clock.advance(dt)
        self.out += self.tracker.end(self.clock.now(), {})

    def wait(self, seconds):
        """Time passes with the finger(s) where they are (the long-press timer ticks)."""
        self.clock.advance(seconds)
        self.out += self.tracker.tick(self.clock.now())


def phone():
    return Driven(core.limits(PHONE_DPI, PHONE_RATIO))


def mm(value, dpi=PHONE_DPI, ratio=PHONE_RATIO):
    return core.mm_to_px(value, dpi, ratio)


class Sizes(unittest.TestCase):
    def test_phone_pixels_per_mm(self):
        self.assertAlmostEqual(core.px_per_mm(PHONE_DPI, PHONE_RATIO), 160 / 25.4, places=3)

    def test_nonsense_dpi_falls_back(self):
        for bad in (None, "x", 0, -5, 5000, float("nan")):
            self.assertEqual(core.screen_dpi(bad), core.FALLBACK_DPI)

    def test_drag_threshold_is_millimetres_on_a_phone(self):
        lim = core.limits(PHONE_DPI, PHONE_RATIO)
        self.assertAlmostEqual(lim["drag_px"], core.DRAG_MM * 160 / 25.4, places=3)
        self.assertGreater(lim["drag_px"], tc.DRAG_PX)  # (8 px is half a millimetre there)

    def test_coarse_screen_keeps_the_pc_limits(self):
        lim = core.limits(96, 1.0)
        self.assertEqual(lim["drag_px"], tc.DRAG_PX)
        self.assertEqual(lim["pinch_px"], tc.PINCH_PX)
        self.assertEqual(lim["jitter_px"], tc.JITTER_PX)

    def test_tablet_and_phone_drag_the_same_millimetres(self):
        phone_mm = core.limits(PHONE_DPI, PHONE_RATIO)["drag_px"] / core.px_per_mm(PHONE_DPI, PHONE_RATIO)
        tablet_mm = core.limits(TABLET_DPI, TABLET_RATIO)["drag_px"] / core.px_per_mm(TABLET_DPI, TABLET_RATIO)
        self.assertAlmostEqual(phone_mm, tablet_mm, places=6)

    def test_pick_radius_in_device_pixels(self):
        self.assertAlmostEqual(core.pick_radius(PHONE_DPI), round(2.0 * 420 / 25.4, 1))
        self.assertEqual(core.pick_radius(96), 7.6)  # (2 mm on a PC screen)
        self.assertEqual(core.pick_radius(30), round(2.0 * core.FALLBACK_DPI / 25.4, 1))
        self.assertEqual(core.pick_radius(1000), core.PICK_RANGE[1])

    def test_coin_position_flips_and_scales(self):
        self.assertEqual(core.coin_position(10, 30, 100, 2.0), (20.0, 140.0))
        self.assertEqual(core.coin_position(0, 0, 50), (0.0, 50.0))


class Clock(unittest.TestCase):
    def test_real_until_driven(self):
        clock = core.Clock(source=lambda: 5.0)
        self.assertEqual(clock.now(), 5.0)
        clock.drive(1.0)
        self.assertEqual(clock.advance(0.5), 1.5)
        self.assertEqual(clock.now(), 1.5)
        clock.release()
        self.assertEqual(clock.now(), 5.0)

    def test_advance_starts_from_the_real_time(self):
        clock = core.Clock(source=lambda: 7.0)
        self.assertEqual(clock.advance(1.0), 8.0)


class PhoneGestures(unittest.TestCase):
    def test_tap_with_a_fingers_wobble_is_a_click(self):
        g = phone()
        g.begin({1: (200, 300)})
        g.update({1: (200 + mm(1.0), 300 + mm(0.5))})
        g.update({1: (200 + mm(1.4), 300)})  # (1.4 mm is 8.8 px: a PC would orbit)
        g.end()
        self.assertEqual(g.out, [("click", 200, 300)])

    def test_drag_past_the_threshold_orbits(self):
        g = phone()
        g.begin({1: (200, 300)})
        g.update({1: (200 + mm(3), 300)})
        g.update({1: (200 + mm(10), 300)})
        g.end()
        self.assertEqual(kinds(g.out), ["orbit", "orbit"])
        self.assertAlmostEqual(sum(a[1] for a in g.out), mm(10))
        self.assertNotIn("click", kinds(g.out))

    def test_drag_on_a_handle_is_the_mouse(self):
        g = phone()
        g.tracker.mouse_like = core.one_finger_is_mouse(False, True)
        g.begin({1: (200, 300)})
        g.update({1: (200, 300 - mm(5))})
        g.update({1: (200, 300 - mm(9))})
        g.end()
        self.assertEqual(kinds(g.out), ["press", "move", "move", "release"])
        self.assertEqual(g.out[0][1:], (200, 300))

    def test_long_press_is_a_right_click_once(self):
        g = phone()
        g.begin({1: (150, 150)})
        g.wait(0.3)
        self.assertEqual(g.out, [])
        g.wait(0.25)
        self.assertEqual(g.out, [("right_click", 150, 150)])
        g.wait(1.0)
        g.end()
        self.assertEqual(g.out, [("right_click", 150, 150)])  # (no click after it)

    def test_held_but_moved_is_not_a_long_press(self):
        g = phone()
        g.begin({1: (150, 150)})
        g.update({1: (150 + mm(4), 150)}, dt=0.1)
        g.wait(0.6)
        g.end()
        self.assertNotIn("right_click", kinds(g.out))

    def test_double_tap_lands_a_few_mm_off(self):
        g = phone()
        g.begin({1: (100, 100)})
        g.end(0.08)
        g.clock.advance(0.15)
        g.begin({1: (100 + mm(4), 100 + mm(2))})  # (a PC's 8 px would make two clicks)
        g.end(0.08)
        self.assertEqual(kinds(g.out), ["click", "double_click"])

    def test_slow_second_tap_is_a_new_click(self):
        g = phone()
        g.begin({1: (100, 100)})
        g.end(0.08)
        g.clock.advance(0.6)
        g.begin({1: (100, 100)})
        g.end(0.08)
        self.assertEqual(kinds(g.out), ["click", "click"])

    def test_two_finger_pan(self):
        g = phone()
        g.begin({1: (100, 300), 2: (200, 300)})
        for i in range(1, 6):
            step = mm(2) * i
            g.update({1: (100 + step, 300 - step), 2: (200 + step, 300 - step)})
        g.end()
        self.assertEqual(set(kinds(g.out)), {"pan"})
        self.assertAlmostEqual(sum(a[1] for a in g.out), mm(10))
        self.assertAlmostEqual(sum(a[2] for a in g.out), -mm(10))

    def test_pinch_scale_follows_the_fingers(self):
        g = phone()
        d0 = mm(20)
        g.begin({1: (300 - d0 / 2, 400), 2: (300 + d0 / 2, 400)})
        for i in range(1, 11):
            d = d0 * (1 + 0.1 * i)  # (spread to twice the distance)
            g.update({1: (300 - d / 2, 400), 2: (300 + d / 2, 400)})
        g.end()
        zooms = [a for a in g.out if a[0] == "zoom"]
        self.assertTrue(zooms)
        self.assertNotIn("pan", kinds(g.out))
        total = math.exp(sum(a[1] for a in zooms))
        jitter = core.limits(PHONE_DPI, PHONE_RATIO)["jitter_px"]
        self.assertAlmostEqual(total, (2 * d0 - jitter) / d0, places=6)  # (follows JITTER behind)
        self.assertGreater(total, 1.8)
        self.assertEqual(zooms[-1][2], (300, 400))  # (about the point between the fingers)

    def test_two_fingers_wobbling_never_zoom(self):
        g = phone()
        g.begin({1: (200, 400), 2: (400, 400)})
        for i in range(1, 11):
            wobble = mm(2) * (1 if i % 2 else -1)  # (under PINCH_MM)
            g.update({1: (200 + 5 * i - wobble, 400), 2: (400 + 5 * i + wobble, 400)})
        g.end()
        self.assertNotIn("zoom", kinds(g.out))

    def test_two_finger_tap_is_a_right_click(self):
        g = phone()
        g.begin({1: (100, 100), 2: (160, 100)})
        g.end(0.1)
        self.assertEqual(g.out, [("right_click", 130.0, 100.0)])


class Choices(unittest.TestCase):
    def test_one_finger(self):
        self.assertFalse(core.one_finger_is_mouse(False, False))  # (a panel open or not: orbit)
        self.assertTrue(core.one_finger_is_mouse(False, True))
        self.assertTrue(core.one_finger_is_mouse(True, False))

    def test_double_tap(self):
        self.assertEqual(core.double_tap(False), "fit")
        self.assertEqual(core.double_tap(True), "double_click")


class Scrollers(unittest.TestCase):
    TREE = ["Gui::TreeWidget", "QTreeWidget", "QTreeView", "QAbstractItemView", "QAbstractScrollArea",
            "QFrame", "QWidget", "QObject"]
    PANEL = ["QScrollArea", "QAbstractScrollArea", "QFrame", "QWidget", "QObject"]
    VIEWER = ["Gui::View3DInventorViewer", "SIM::Coin3D::Quarter::QuarterWidget", "QGraphicsView",
              "QAbstractScrollArea", "QFrame", "QWidget", "QObject"]
    CONSOLE = ["Gui::PythonConsole", "Gui::TextEdit", "QPlainTextEdit", "QAbstractScrollArea", "QFrame",
               "QWidget", "QObject"]

    def test_lists_trees_and_panels_scroll(self):
        self.assertTrue(core.wants_scroller(self.TREE))
        self.assertTrue(core.wants_scroller(self.PANEL))
        self.assertTrue(core.is_item_view(self.TREE))
        self.assertFalse(core.is_item_view(self.PANEL))

    def test_the_3d_view_and_its_area_never(self):
        self.assertFalse(core.wants_scroller(self.VIEWER))
        self.assertFalse(core.wants_scroller(["QMdiArea", "QAbstractScrollArea", "QFrame", "QWidget"]))

    def test_headers_never(self):
        header = ["QHeaderView", "QAbstractItemView", "QAbstractScrollArea", "QFrame", "QWidget"]
        self.assertFalse(core.wants_scroller(header))

    def test_typed_text_never_read_only_text_yes(self):
        self.assertFalse(core.wants_scroller(self.CONSOLE, editable=True))
        self.assertTrue(core.wants_scroller(self.CONSOLE, editable=False))

    def test_not_a_scroll_area(self):
        self.assertFalse(core.wants_scroller(["QWidget", "QObject"]))
        self.assertFalse(core.wants_scroller([]))


if __name__ == "__main__":
    unittest.main()
