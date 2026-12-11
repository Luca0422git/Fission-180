# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's own colours follow Fission's look: Dark, Light and Neon Lights (Luca, 2026-12-11: "we
have three themes. Light, Dark, and Neon Lights. The vr port need to support all 3").
fission180/vr_look.py's pure part: the VR roles from a look's palette. Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import theme  # noqa: E402
from fission180 import vr_look  # noqa: E402

NEON = dict(theme.DARK, primary="#ff2bd6", secondary="#00f0ff", alert="#ff3b3b", outline="#ffe600",
            background="#07030f", primary_dim="#7a1872", grid_major="#5a1f63")
ROLES = ("panel", "panel_text", "text_dim", "accent", "key", "key_other", "key_op", "field", "field_text",
         "hover", "warn", "warn_text", "laser", "grid", "controller", "label_backing")


class Roles(unittest.TestCase):
    def test_every_role_in_every_look(self):
        for name, palette in (("dark", theme.DARK), ("light", theme.LIGHT), ("neon", NEON)):
            roles = vr_look.roles(name, palette)
            for role in ROLES:
                self.assertIn(role, roles, (name, role))
                self.assertRegex(roles[role], r"^#[0-9a-f]{6}$", (name, role))

    def test_dark_keeps_todays_vr_colours(self):
        r = vr_look.roles("dark", theme.DARK)
        self.assertEqual(r["accent"], "#3fa9f5")  # Fission blue: true size, the laser, the grid
        self.assertEqual(r["laser"], "#3fa9f5")
        self.assertEqual(r["grid"], "#3fa9f5")
        self.assertEqual(r["warn"], "#ffb000")  # amber: not true size
        self.assertEqual(r["panel"], theme.DARK["chrome"])
        self.assertEqual(r["panel_text"], theme.DARK["text"])

    def test_light_panels_are_light(self):
        r = vr_look.roles("light", theme.LIGHT)
        self.assertEqual(r["panel"], theme.LIGHT["chrome"])
        self.assertEqual(r["panel_text"], theme.LIGHT["text"])
        self.assertLess(vr_look.luminance(r["panel_text"]), vr_look.luminance(r["panel"]))
        self.assertGreater(vr_look.luminance(r["controller"]), 0.5, "light controllers")

    def test_neon_uses_its_own_colours(self):
        r = vr_look.roles("neon", NEON)
        self.assertEqual(r["laser"], "#ff2bd6")
        self.assertEqual(r["grid"], "#ff2bd6")
        self.assertEqual(r["controller"], "#ff2bd6")
        self.assertEqual(r["warn"], "#00f0ff", "neon's second colour, not amber")
        self.assertEqual(r["accent"], NEON["accent"])

    def test_readable_text_on_panels(self):
        for name, palette in (("dark", theme.DARK), ("light", theme.LIGHT), ("neon", NEON)):
            r = vr_look.roles(name, palette)
            for text, ground in (("panel_text", "panel"), ("field_text", "field"), ("warn_text", "warn")):
                self.assertGreater(vr_look.contrast(r[text], r[ground]), 3.0, (name, text, ground))

    def test_rgb01_and_unknown_look(self):
        self.assertEqual(vr_look.rgb01("#ff0000"), (1.0, 0.0, 0.0))
        self.assertEqual(vr_look.roles("something", {}), vr_look.roles("dark", theme.DARK))


if __name__ == "__main__":
    unittest.main()
