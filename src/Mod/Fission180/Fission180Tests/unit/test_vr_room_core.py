# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR room's pure parts (fission180/vr_room_core.py): the scale label's words (never "1:1"
unless the world is at exactly true size), the floor grid, the drawn controller's ring, the 10 cm
ruler beside the design, the status display on the right controller, the laser's dot, the floor
grid only in View. Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_math as m  # noqa: E402
from fission180 import vr_room_core as core  # noqa: E402


class ScaleLabel(unittest.TestCase):
    def test_true_size_only_at_exactly_one(self):
        self.assertEqual(core.scale_text(1.0), "1:1")
        self.assertEqual(core.scale_label(1.0), ("1:1", core.TRUE_COLOUR))
        for scale in (1.0 + 1e-9, 0.9999999, 1.04, 0.96, 1.0004, 0.99951):
            text = core.scale_text(scale)
            self.assertNotEqual(text, "1:1", scale)
            self.assertNotIn(text, ("1x", "1.0x", "1.00x"), scale)
            self.assertEqual(core.scale_label(scale)[1], core.SCALED_COLOUR, scale)

    def test_shift_held_shows_a_plus(self):
        # the left trigger held as Shift (the audit of 2026-12-14, item 7): the clicks add
        self.assertEqual(core.scale_label(1.0, adding=True), ("+ 1:1", core.TRUE_COLOUR))
        self.assertEqual(core.scale_label(2.0, adding=True), ("+ 2x", core.SCALED_COLOUR))
        self.assertEqual(core.scale_label(2.0, adding=False), ("2x", core.SCALED_COLOUR))

    def test_words_for_other_scales(self):
        self.assertEqual(core.scale_text(2.4), "2.4x")
        self.assertEqual(core.scale_text(2.0), "2x")
        self.assertEqual(core.scale_text(2.44), "2.4x")
        self.assertEqual(core.scale_text(12.3), "12x")
        self.assertEqual(core.scale_text(50.0), "50x")
        self.assertEqual(core.scale_text(0.5), "0.5x")
        self.assertEqual(core.scale_text(0.25), "0.25x")
        self.assertEqual(core.scale_text(0.02), "0.02x")
        self.assertEqual(core.scale_text(1.04), "1.04x")
        self.assertEqual(core.scale_text(0.999), "0.999x")

    def test_colours_are_fission_blue_and_amber(self):
        self.assertEqual(core.TRUE_COLOUR.lower(), "#3fa9f5")
        self.assertNotEqual(core.SCALED_COLOUR.lower(), core.TRUE_COLOUR.lower())


class FloorGrid(unittest.TestCase):
    def test_two_metres_square_in_ten_centimetre_steps(self):
        lines = core.grid_lines()
        self.assertEqual(len(lines), 42)  # 21 lines each way
        xs = sorted({round(a[0], 6) for a, b in lines if a[0] == b[0]})
        self.assertEqual(len(xs), 21)
        self.assertAlmostEqual(xs[0], -1.0)
        self.assertAlmostEqual(xs[-1], 1.0)
        self.assertAlmostEqual(xs[1] - xs[0], 0.1)
        for a, b in lines:
            self.assertAlmostEqual(m.length((b[0] - a[0], 0.0, b[1] - a[1])), 2.0)


class Ring(unittest.TestCase):
    def test_ring_points_lie_on_the_tube(self):
        points, faces = core.ring_mesh(0.04, 0.005, around=12, sides=6)
        self.assertEqual(len(points), 12 * 6)
        self.assertEqual(len(faces), 12 * 6)
        for p in points:
            r = m.length((p[0], 0.0, p[2]))  # the ring lies flat in XZ
            tube = m.length((r - 0.04, p[1], 0.0))
            self.assertAlmostEqual(tube, 0.005, places=6)
        for face in faces:
            self.assertEqual(len(face), 4)
            self.assertTrue(all(0 <= i < len(points) for i in face))


class Ruler(unittest.TestCase):
    def test_ten_centimetres_beside_the_design(self):
        r = core.ruler((0.0, 0.0, 0.0), (400.0, 200.0, 100.0))
        start, end = r["start"], r["end"]
        self.assertAlmostEqual(m.length(m.sub(end, start)), 100.0)  # millimetres of the design
        self.assertGreater(start[0], 400.0)  # right of the design, not inside it
        self.assertAlmostEqual(start[2], 0.0)  # standing on the design's bottom
        self.assertEqual(r["text"], "10 cm")
        self.assertEqual(len(r["ticks"]), 11)  # every centimetre
        self.assertGreater(r["ticks"][5][1], r["ticks"][4][1])  # the 5 cm one is longer


class StatusDisplay(unittest.TestCase):
    """Luca (2026-12-12): the scale label "is kind of just floating ... it gets in the way ...
    anchor that to the right controller": a small status display in the right controller's grip
    space (OpenXR's grip: -Z along the handle, +Y over the knuckles), static to the controller."""

    def test_above_and_behind_the_controllers_face(self):
        (x, y, z), _turn = core.status_pose()
        self.assertAlmostEqual(x, 0.0)
        self.assertGreater(y, 0.03)  # over the knuckles, clear of the controller
        self.assertGreater(z, 0.02)  # towards the wrist: clear of the laser, which starts in front
        self.assertLess(m.length((x, y, z)), 0.12)  # on the controller, not floating away

    def test_read_held_like_the_left_controller(self):
        """Luca (2026-12-13): "The scale should be viewable at a more reasonable angle like my
        left controller" (he had to tip the right controller forward to read it): it faces the way
        the left controller's palette faces, held the same way."""
        from fission180 import vr_menus_core

        _at, turn = core.status_pose()
        palette_turn = vr_menus_core.PALETTE_FRAME[1]
        for axis in ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)):
            got, want = m.qrot(turn, axis), m.qrot(palette_turn, axis)
            for a, b in zip(got, want):
                self.assertAlmostEqual(a, b, places=6)

    def test_small(self):
        self.assertGreaterEqual(core.STATUS_HEIGHT, 0.015)
        self.assertLessEqual(core.STATUS_HEIGHT, 0.03)


class LaserDot(unittest.TestCase):
    def test_sixty_percent_smaller(self):
        # Luca (2026-12-12): the dot "shrunk down maybe 60%": 6 mm -> 2.4 mm
        self.assertAlmostEqual(core.LASER_DOT_RADIUS, 0.006 * 0.4)


class GridOnlyInView(unittest.TestCase):
    def test_only_in_the_view_workspace(self):
        # Luca (2026-12-12): good in View, but it fights the sketch planes while building
        self.assertTrue(core.ruler_shown(False))
        self.assertFalse(core.ruler_shown(True))  # (Luca, 2026-12-13: in View only the bodies)
        self.assertTrue(core.grid_shown(True, True))
        self.assertFalse(core.grid_shown(True, False))
        self.assertFalse(core.grid_shown(False, True))  # (not on the floor yet)
        self.assertFalse(core.grid_shown(True, True, True))  # (passthrough: the real floor is there)
        self.assertTrue(core.grid_shown(True, True, False))


class FrontBand(unittest.TestCase):
    """VR's own things (panels, controllers, the laser) are drawn in the front part of the depth
    buffer (review I1): in front of every part of the design further than 5 cm from the eye,
    with the eye cameras' planes (Fission180XR: near 2 cm, far 1000 m)."""

    @staticmethod
    def depth(z, near=0.02, far=1000.0):
        return (far / (far - near)) * (1.0 - near / z)

    def test_band_is_the_front_half_at_most(self):
        low, high = core.UI_DEPTH
        self.assertEqual(low, 0.0)
        self.assertLessEqual(high, 0.5)

    def test_design_from_5_cm_on_is_behind_the_band(self):
        high = core.UI_DEPTH[1]
        for z in (0.05, 0.3, 1.0, 50.0):
            self.assertGreater(self.depth(z), high)


if __name__ == "__main__":
    unittest.main()
