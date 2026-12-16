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
         "hover", "warn", "warn_text", "laser", "grid", "controller", "label_backing", "refusal", "box_window",
         "box_crossing")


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

    def test_vr_messages_refusals_are_orange_and_readable(self):
        """VR's message line (vr_feedback): a refusal in orange, as the sketch tool's own refusal
        (sketch_draw.HINT_STYLE), readable on the line's backing in every look."""
        self.assertEqual(vr_look.roles("dark", theme.DARK)["refusal"], vr_look.REFUSAL)
        for name, palette in (("dark", theme.DARK), ("light", theme.LIGHT), ("neon", NEON)):
            r = vr_look.roles(name, palette)
            self.assertGreaterEqual(vr_look.contrast(r["refusal"], r["label_backing"]), 4.5, name)
            red, green, blue = _rgb(r["refusal"])
            self.assertTrue(red > green > blue, (name, r["refusal"]))  # orange, whatever its lightness

    def test_the_selection_box_has_the_desktops_colours(self):
        from fission180 import selection_core

        def hex_of(rgba):
            return "#%02x%02x%02x" % tuple(int(round(c * 255.0)) for c in rgba[:3])

        for name, palette in (("dark", theme.DARK), ("light", theme.LIGHT), ("neon", NEON)):
            r = vr_look.roles(name, palette)
            self.assertEqual(r["box_window"], hex_of(selection_core.WINDOW_LINE), name)
            self.assertEqual(r["box_crossing"], hex_of(selection_core.CROSSING_LINE), name)

    def test_rgb01_and_unknown_look(self):
        self.assertEqual(vr_look.rgb01("#ff0000"), (1.0, 0.0, 0.0))
        self.assertEqual(vr_look.roles("something", {}), vr_look.roles("dark", theme.DARK))


def _rgb(hex_colour):
    return tuple(int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))


class AwayFromTheKey(unittest.TestCase):
    """Luca (2026-12-12): the green screen keys out every pixel of its colour, so VR's own colours
    (the laser, the grid, the controllers, the panels, the label) stay clear of it while keying
    is on."""

    def test_distance(self):
        self.assertEqual(vr_look.distance((0, 0, 0), (0, 0, 0)), 0.0)
        self.assertAlmostEqual(vr_look.distance((0, 0, 0), (255, 255, 255)), 441.67, places=1)
        self.assertAlmostEqual(vr_look.distance("#000000", (3, 4, 0)), 5.0)

    def test_far_colours_are_untouched(self):
        self.assertEqual(vr_look.away_from_key("#3fa9f5", (0, 255, 0)), "#3fa9f5")
        self.assertEqual(vr_look.away_from_key("#ffb000", (0, 0, 0)), "#ffb000")

    def test_near_colours_are_nudged_until_clearly_different(self):
        keys = [(0, 0, 0), (255, 255, 255), (0, 255, 0), (0, 177, 64), (255, 0, 255), (0, 0, 255), (128, 128, 128),
                (63, 169, 245)]
        colours = ["#000000", "#ffffff", "#00ff00", "#10e010", "#3fa9f5", "#2a2a2a", "#808080", "#00b140", "#f0f2f5",
                   "#ff2bd6", "#7f7f7f"]
        for key in keys:
            for colour in colours:
                out = vr_look.away_from_key(colour, key)
                self.assertRegex(out, r"^#[0-9a-f]{6}$")
                self.assertGreaterEqual(vr_look.distance(out, key), vr_look.KEY_DISTANCE, (colour, key, out))
                if vr_look.distance(colour, key) >= vr_look.KEY_DISTANCE:
                    self.assertEqual(out, colour)

    def test_nudged_no_further_than_needed(self):
        # straight away from the key: a dark grey on a black key becomes a lighter grey
        out = _rgb(vr_look.away_from_key("#202020", (0, 0, 0)))
        self.assertEqual(out[0], out[1])
        self.assertEqual(out[1], out[2])
        self.assertLess(vr_look.distance(out, (0, 0, 0)), vr_look.KEY_DISTANCE + 2.0)
        # a green near a green key keeps its hue as far as it can
        out = _rgb(vr_look.away_from_key("#20e020", (0, 255, 0)))
        self.assertGreater(out[1], out[0])

    def test_the_key_itself_moves(self):
        for key in ((0, 0, 0), (255, 255, 255), (0, 255, 0), (128, 128, 128)):
            hex_key = "#%02x%02x%02x" % key
            self.assertGreaterEqual(vr_look.distance(vr_look.away_from_key(hex_key, key), key), vr_look.KEY_DISTANCE)

    def test_roles_for_a_key(self):
        for name, palette in (("dark", theme.DARK), ("light", theme.LIGHT), ("neon", NEON)):
            plain = vr_look.roles(name, palette)
            for key in ((0, 0, 0), (255, 255, 255), (0, 255, 0), _rgb(plain["laser"]), _rgb(plain["panel"])):
                r = vr_look.roles_for_key(plain, key)
                self.assertEqual(set(r), set(plain))
                for role, value in r.items():
                    self.assertGreaterEqual(vr_look.distance(value, key), vr_look.KEY_DISTANCE, (name, key, role))
                for text, ground in (("panel_text", "panel"), ("field_text", "field"), ("warn_text", "warn")):
                    self.assertGreater(vr_look.contrast(r[text], r[ground]), 3.0, (name, key, text, ground))
        self.assertEqual(vr_look.roles_for_key(plain, None), plain)

    def test_conflicts_list_the_looks_colours_near_the_key(self):
        near = vr_look.conflicts(theme.DARK, (40, 40, 40))
        names = [n for n, _c in near]
        self.assertIn("view", names)  # #2a2a2a
        self.assertNotIn("accent", names)
        self.assertEqual(near[0][0], "view", "nearest first")
        for name, colour in near:
            self.assertEqual(theme.DARK[name], colour)
        self.assertEqual(vr_look.conflicts(theme.DARK, (0, 255, 0)), [])
        self.assertIn("primary", [n for n, _c in vr_look.conflicts(NEON, (255, 40, 214))])
        self.assertEqual(vr_look.conflicts({"x": "not a colour", "y": 3}, (0, 0, 0)), [])


def _neon(preset):
    """The colours the Y palette and the ≡ menu paint with in a Neon Lights preset (vr_menus:
    Dark's names, the look's palette on top)."""
    from fission180 import neon_palette

    return dict(theme.DARK, **neon_palette.derive(neon_palette.roles(preset)))


class TheMenusColours(unittest.TestCase):
    """Review (2026-12-12): the Y palette and the ≡ menu painted the look's palette as it is,
    so with the green screen on, dark fills of Dark and of every Neon Lights preset were keyed
    out by a black key (the palette went see-through in the headset: Luca's complaint), Red
    Pill's accent by the default green one, Judy's by a magenta one. palette_for_key keeps them
    clear of the key, as VR's other own colours (the number pad, the laser, the label)."""

    GROUNDS = ("chrome", "menu", "button", "header")

    def assertClear(self, palette, key, what):
        out = vr_look.palette_for_key(palette, key)
        self.assertEqual(set(out), {k for k, v in palette.items() if isinstance(v, str) and v.startswith("#")})
        for name, value in out.items():
            self.assertGreaterEqual(vr_look.distance(value, key), vr_look.KEY_DISTANCE, (what, key, name, value))
        for ground in self.GROUNDS:  # the text stays readable (even when the key is the text's colour)
            before = vr_look.contrast(palette["text"], palette[ground])
            self.assertGreaterEqual(vr_look.contrast(out["text"], out[ground]), min(3.0, before) - 1e-6,
                                    (what, key, ground))
        return out

    def test_dark_with_a_black_key(self):
        black = (0, 0, 0)
        near = [n for n, _c in vr_look.conflicts(theme.DARK, black)]
        self.assertIn("header", near)  # (the groups' ring: within the key's reach as it is)
        out = self.assertClear(theme.DARK, black, "dark")
        self.assertEqual(out["chrome"], theme.DARK["chrome"], "a colour far from the key is kept")
        self.assertEqual(out["accent"], theme.DARK["accent"])

    def test_every_neon_preset_with_a_black_key(self):
        from fission180 import neon_palette

        for preset in neon_palette.ORDER:
            self.assertClear(_neon(preset), (0, 0, 0), preset)

    def test_neon_accents_near_their_keys(self):
        self.assertLess(vr_look.distance(_neon("red_pill")["accent"], (0, 255, 0)), vr_look.KEY_DISTANCE)
        self.assertClear(_neon("red_pill"), (0, 255, 0), "red_pill")
        self.assertLess(vr_look.distance(_neon("judy")["accent"], (255, 0, 255)), vr_look.KEY_DISTANCE)
        self.assertClear(_neon("judy"), (255, 0, 255), "judy")

    def test_light_and_other_keys(self):
        for key in ((255, 255, 255), (0, 255, 0), _rgb(theme.DARK["chrome"]), _rgb(theme.DARK["text"])):
            self.assertClear(theme.DARK, key, "dark")
            self.assertClear(theme.LIGHT, key, "light")

    def test_keying_off_keeps_the_look_exactly(self):
        for palette in (theme.DARK, theme.LIGHT, _neon("red_pill")):
            self.assertEqual(vr_look.palette_for_key(palette, None), palette)
        self.assertEqual(vr_look.palette_for_key({"a": "#ABCDEF", "b": 3, "c": "none"}, None), {"a": "#ABCDEF"})


class TheKeyInUse(unittest.TestCase):
    def tearDown(self):
        vr_look.set_key(None)

    def test_current_follows_the_key(self):
        vr_look.set_key(None)
        plain = vr_look.current()
        before = vr_look.key()
        vr_look.set_key((63, 169, 245))  # Fission blue as the green-screen colour
        self.assertEqual(vr_look.key_rgb(), (63, 169, 245))
        self.assertNotEqual(vr_look.key(), before, "painted things repaint")
        shifted = vr_look.current()
        self.assertNotEqual(shifted["laser"], plain["laser"])
        self.assertGreaterEqual(vr_look.distance(shifted["laser"], (63, 169, 245)), vr_look.KEY_DISTANCE)
        self.assertEqual(vr_look.safe("#3fa9f5"), shifted["accent"])
        vr_look.set_key(None)
        self.assertEqual(vr_look.current(), plain)
        self.assertEqual(vr_look.safe("#3fa9f5"), "#3fa9f5")

    def test_key_conflicts_of_the_current_look(self):
        near = vr_look.key_conflicts((63, 169, 245))
        self.assertIn("accent", [n for n, _c in near])
        self.assertEqual(vr_look.key_conflicts(None), [])


if __name__ == "__main__":
    unittest.main()
