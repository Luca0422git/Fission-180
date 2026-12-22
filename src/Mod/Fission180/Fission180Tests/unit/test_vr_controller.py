# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's drawn controllers (fission180/vr_controller_core.py): the shipped model data (the Meta
Quest Touch Plus model, vr_assets/controller_left.json / _right.json and their textures, made by
tools/fission180/import_vr_controller.py) loads, has every part, stays low poly, has the real
controller's layout in OpenXR's grip space; the parts move and light up with the hand; the three
looks recolour it, clear of a green-screen key. Runs without FreeCAD."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from Fission180Tests.headless import work_clock  # noqa: E402
from fission180 import vr_controller_core as core  # noqa: E402
from fission180 import vr_math as m  # noqa: E402


def model(side):
    return core.load(side)


def box(points):
    xs, ys, zs = zip(*points)
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


class Hand:
    """A pretend vr_input.Hand."""

    def __init__(self, trigger=0.0, squeeze=0.0, stick=(0.0, 0.0), down=(), touched=()):
        self.trigger, self.squeeze, self.stick = trigger, squeeze, stick
        self._down, self._touched = set(down), set(touched)

    def down(self, name):
        return name in self._down

    def touched(self, name):
        return name in self._touched


class TheData(unittest.TestCase):
    def test_loads_fast_with_every_part(self):
        core._CACHE.clear()
        start = work_clock.start()
        for side in core.SIDES:
            mod = model(side)
            self.assertEqual(mod.side, side)
            self.assertEqual(tuple(p.name for p in mod.parts), core.PART_NAMES[side])
        self.assertLess(work_clock.since(start), 2.0)

    def test_the_real_controller_low_poly(self):
        # Luca: "Something low poly count is fine. I don't think 10,000 triangles is very low
        # poly." The Meta Quest Touch Plus model: 4,470 triangles a controller.
        self.assertLessEqual(core.BUDGET, 5000)
        for side in core.SIDES:
            total = model(side).triangle_count
            self.assertLessEqual(total, core.BUDGET, side)
            self.assertGreater(total, 3000, "the import lost parts of the model")

    def test_arrays_fit_together(self):
        for side in core.SIDES:
            for part in model(side).parts:
                n = len(part.vertices)
                self.assertEqual(len(part.normals), n, part.name)
                self.assertEqual(len(part.uvs), n, part.name)
                self.assertTrue(all(-1e-6 <= c <= 1.0 + 1e-6 for uv in part.uvs for c in uv), part.name)
                self.assertEqual(len(part.triangles) % 3, 0, part.name)
                self.assertGreaterEqual(part.triangle_count, 8, part.name)
                self.assertTrue(all(0 <= i < n for i in part.triangles), part.name)
                self.assertTrue(all(abs(m.length(nv) - 1.0) < 1e-6 for nv in part.normals), part.name)
                self.assertIn(part.tone, ("light", "dark", "two"), part.name)
                index = part.coord_index()
                self.assertEqual(len(index), part.triangle_count * 4)
                self.assertEqual(index[3::4], [-1] * part.triangle_count)

    def test_facing_out(self):
        """The triangles turn counter-clockwise seen from outside (Coin draws only their front:
        SoShapeHints SOLID) and the vertex normals agree with them."""
        for side in core.SIDES:
            for part in model(side).parts:
                v, t, nv = part.vertices, part.triangles, part.normals
                bad = 0
                for i in range(0, len(t), 3):
                    a, b, c = t[i], t[i + 1], t[i + 2]
                    tn = m.cross(m.sub(v[b], v[a]), m.sub(v[c], v[a]))
                    if m.length(tn) < 1e-14:
                        continue
                    if m.dot(tn, m.add(m.add(nv[a], nv[b]), nv[c])) < 0:
                        bad += 1
                self.assertLess(bad, part.triangle_count * 0.01 + 1, (side, part.name, bad))

    def test_texture_and_tones(self):
        for side in core.SIDES:
            mod = model(side)
            self.assertTrue(os.path.isfile(mod.texture_path), mod.texture_path)
            with open(mod.texture_path, "rb") as handle:
                self.assertEqual(handle.read(8), b"\x89PNG\r\n\x1a\n")
            for name in ("light", "dark", "label"):
                self.assertEqual(len(mod.tones[name]), 3, name)
            self.assertGreater(sum(mod.tones["light"]), sum(mod.tones["label"]))
            self.assertGreater(sum(mod.tones["label"]), sum(mod.tones["dark"]))
            # as on the real one: white plastic, a dark face, dark buttons and stick
            for name, tone in (("trigger", "light"), ("grip", "light"), ("stick", "dark"), ("primary", "dark"),
                               ("secondary", "dark"), ("body", "two")):
                self.assertEqual(mod.part(name).tone, tone, (side, name))

    def test_its_licence_ships_with_it(self):
        path = os.path.join(core.ASSETS, "controller-model-LICENSE.md")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("MIT License", text)
        self.assertIn("Permission is hereby granted", text)

    def test_size_like_the_real_one(self):
        """About 123 x 68 x 51 mm."""
        lo, hi = box(model("right").part("body").vertices)
        size = sorted(h - l for l, h in zip(lo, hi))
        self.assertTrue(0.04 < size[0] < 0.07, size)
        self.assertTrue(0.10 < size[2] < 0.14, size)

    def test_a_mirrored_pair(self):
        for name in ("body", "trigger", "grip", "stick", "primary", "secondary"):
            lo_r, hi_r = box(model("right").part(name).vertices)
            lo_l, hi_l = box(model("left").part(name).vertices)
            self.assertAlmostEqual(lo_l[0], -hi_r[0], delta=0.001, msg=name)
            self.assertAlmostEqual(hi_l[0], -lo_r[0], delta=0.001, msg=name)
            self.assertAlmostEqual(lo_l[1], lo_r[1], delta=0.001, msg=name)
            self.assertAlmostEqual(hi_l[2], hi_r[2], delta=0.001, msg=name)
        self.assertEqual(model("left").part("menu").input, "menu")
        self.assertIsNone(model("right").part("menu"))  # (its system button is Meta's: no input)
        self.assertEqual((model("right").part("primary").label, model("right").part("secondary").label), ("A", "B"))
        self.assertEqual((model("left").part("primary").label, model("left").part("secondary").label), ("X", "Y"))

    def test_face_layout(self):
        """As on the real Quest 3 controllers (Luca: "The thumbstick and the buttons should be
        reversed"): seen from above, the stick on the OUTER side (the left one's on the left, the
        right one's on the right), the buttons on the inner side; B / Y further forward and
        further up than A / X; the left one's menu button under its stick."""
        for side, outer in (("right", 1.0), ("left", -1.0)):
            mod = model(side)

            def middle(name):
                lo, hi = box(mod.part(name).vertices)
                return tuple((a + b) / 2.0 for a, b in zip(lo, hi))

            stick, a, b = middle("stick"), middle("primary"), middle("secondary")
            self.assertGreater(outer * stick[0], 0.005, side)
            self.assertGreater(outer * (stick[0] - a[0]), 0.008, side)
            self.assertGreater(outer * (stick[0] - b[0]), 0.008, side)
            self.assertLess(outer * b[0], outer * a[0], side)  # (B / Y the furthest in)
            self.assertLess(b[1], a[1], side)  # (-Y: forward in grip space)
            self.assertLess(b[2], a[2], side)  # (-Z: up the controller)
        menu, stick = model("left").part("menu"), model("left").part("stick")
        self.assertLess(box(menu.vertices)[1][0], 0.0)  # (outer side)
        self.assertGreater(sum(p[2] for p in menu.vertices) / len(menu.vertices), stick.pivot[2])

    def test_held_like_the_real_one(self):
        """OpenXR's grip pose: its origin in the handle where the palm is, -Z up the handle (the
        face is at -Z), +X to the right, the trigger in front (-Y)."""
        body = model("right").part("body").vertices
        ring = [p for p in body if abs(p[2]) < 0.004]
        lo, hi = box(ring)
        self.assertTrue(lo[0] < -0.01 and hi[0] > 0.01, (lo, hi))  # the handle round the origin
        self.assertTrue(lo[1] < -0.01 and hi[1] > 0.01, (lo, hi))
        lo, hi = box(body)
        self.assertLess(lo[2], -0.04)  # the head, above the hand
        self.assertGreater(hi[2], 0.04)  # the handle's end, below it
        face = model("right").part("primary").vertices
        self.assertLess(box(face)[1][2], -0.01)
        trig_lo, trig_hi = box(model("right").part("trigger").vertices)
        self.assertLess(trig_hi[1], -0.01)  # in front of the handle

    def test_neon_outlines(self):
        """Round every hole in the body (the face plate, the buttons, the stick, the trigger),
        the same on both: a mirrored pair."""
        counts = {side: len(model(side).lines.get("rims") or []) for side in core.SIDES}
        self.assertGreaterEqual(counts["right"], 10)
        self.assertEqual(counts["left"], counts["right"])


class Moving(unittest.TestCase):
    def test_at_rest_nothing_moves(self):
        state = core.state_of(Hand())
        for part in model("right").parts:
            self.assertEqual(core.motion(part, state)[0], (0.0, 0.0, 0.0), part.name)
            rot = core.motion(part, state)[1]
            self.assertAlmostEqual(rot[3], 1.0, places=9, msg=part.name)
            self.assertEqual(core.glow(part, state), core.NONE, part.name)

    def _moved(self, part, state, point):
        translation, rotation, centre = core.motion(part, state)
        return m.add(m.add(centre, m.qrot(rotation, m.sub(point, centre))), translation)

    def test_trigger_swings_back_towards_the_handle(self):
        for side in core.SIDES:
            trigger = model(side).part("trigger")
            tip = max(trigger.vertices, key=lambda p: p[2])  # (the lowest point: +Z is down)
            pulled = self._moved(trigger, core.state_of(Hand(trigger=1.0)), tip)
            self.assertGreater(pulled[1] - tip[1], 0.004, side)  # back (+Y) several mm
            half = self._moved(trigger, core.state_of(Hand(trigger=0.5)), tip)
            self.assertTrue(tip[1] < half[1] < pulled[1], side)
            self.assertLess(abs(pulled[0] - tip[0]), 0.3 * (pulled[1] - tip[1]), side)  # (hardly sideways)

    def test_buttons_go_in(self):
        for side in core.SIDES:
            mod = model(side)
            for name in ("primary", "secondary"):
                part = mod.part(name)
                down = core.motion(part, core.state_of(Hand(down=(name,))))[0]
                self.assertAlmostEqual(m.length(down), part.travel)
                self.assertGreater(down[2], 0.0)  # into the face (+Z: down the controller)
            if side == "left":  # (the menu cap is part of the body in the model: it lights, it does not move)
                menu = mod.part("menu")
                state = core.state_of(Hand(down=("menu",)))
                self.assertEqual(core.motion(menu, state), core.IDENTITY)
                self.assertEqual(core.glow(menu, state), core.PRESSED)
            grip = mod.part("grip")
            lo, hi = box(grip.vertices)
            centre = tuple((a + b) / 2.0 for a, b in zip(lo, hi))
            squeezed = self._moved(grip, core.state_of(Hand(squeeze=1.0)), centre)
            half = self._moved(grip, core.state_of(Hand(squeeze=0.5)), centre)
            # into the handle: its middle comes closer to the handle's middle line (X = Y = 0)
            before, after = math.hypot(centre[0], centre[1]), math.hypot(squeezed[0], squeezed[1])
            self.assertGreater(before - after, 0.0005, side)
            self.assertTrue(after < math.hypot(half[0], half[1]) < before, side)

    def test_stick_tilts_where_it_is_pushed(self):
        for side in core.SIDES:
            stick = model(side).part("stick")
            top = min(stick.vertices, key=lambda p: m.dot(p, stick.z))  # (z: out of the face...)
            top = max(stick.vertices, key=lambda p: m.dot(m.sub(p, stick.pivot), stick.z))
            right = self._moved(stick, core.state_of(Hand(stick=(1.0, 0.0))), top)
            self.assertGreater(right[0] - top[0], 0.002, side)  # pushed right: the top goes right (+X)
            forward = self._moved(stick, core.state_of(Hand(stick=(0.0, 1.0))), top)
            self.assertLess(m.dot(m.sub(forward, top), (0.0, 1.0, 0.0)), -0.001, side)  # forward: -Y
            tilt = core.motion(stick, core.state_of(Hand(stick=(1.0, 0.0))))[1]
            self.assertAlmostEqual(2 * math.acos(min(abs(tilt[3]), 1.0)), stick.angle, places=6)
            clicked = core.motion(stick, core.state_of(Hand(down=("stick",))))[0]
            self.assertAlmostEqual(m.length(clicked), stick.travel)

    def test_glow_pressed_and_touched(self):
        mod = model("right")
        a, b, stick = mod.part("primary"), mod.part("secondary"), mod.part("stick")
        state = core.state_of(Hand(down=("primary",), touched=("secondary", "thumbrest", "stick")))
        self.assertEqual(core.glow(a, state), core.PRESSED)
        self.assertEqual(core.glow(b, state), core.TOUCHED)
        self.assertEqual(core.glow(stick, state), core.TOUCHED)
        self.assertEqual(core.glow(mod.part("body"), state), core.NONE)
        trigger = mod.part("trigger")
        self.assertEqual(core.glow(trigger, core.state_of(Hand(trigger=0.01))), core.NONE)
        part = core.glow(trigger, core.state_of(Hand(trigger=0.5)))
        self.assertTrue(core.TOUCHED < part < core.PRESSED)
        self.assertEqual(core.glow(trigger, core.state_of(Hand(trigger=0.9, down=("trigger",)))), core.PRESSED)
        self.assertEqual(core.glow(trigger, core.state_of(Hand(touched=("trigger",)))), core.TOUCHED)

    def test_state_of_a_hand_without_touch(self):
        class Old:
            trigger, squeeze, stick = 0.2, 0.0, (0.0, 0.0)

            def down(self, name):
                return False

        state = core.state_of(Old())
        self.assertEqual(state.touched, frozenset())
        self.assertEqual(core.state_of(None).key(), core.State().key())
        junk = core.State(trigger=float("nan"), squeeze=3.0, stick=(5.0, -9.0))
        self.assertEqual((junk.trigger, junk.squeeze, junk.stick), (0.0, 1.0, (1.0, -1.0)))


class Colours(unittest.TestCase):
    ROLES = {"accent": "#3fa9f5", "controller": "#ff2a6d"}

    def test_light_is_the_real_white_quest_3(self):
        c = core.colours("light", self.ROLES)
        self.assertEqual(tuple(round(v * 255) for v in c["light"]), (226, 226, 226))
        self.assertEqual(tuple(round(v * 255) for v in c["dark"]), (35, 35, 35))
        self.assertEqual(core.hex_colour(c["label"]), "#a3aab1")
        self.assertFalse(c["lines_on"])

    def test_dark_is_dark_plastic(self):
        c = core.colours("dark", self.ROLES)
        self.assertLess(max(c["light"]), 0.25)  # (the white parts: dark grey plastic)
        self.assertLess(sum(c["dark"]), sum(c["light"]))  # (the face darker still)
        self.assertGreater(sum(c["label"]), sum(c["light"]) + 0.6)  # (the letters readable)
        self.assertFalse(c["lines_on"])
        self.assertAlmostEqual(c["accent"][2], 0xf5 / 255.0)

    def test_neon_edges(self):
        c = core.colours("neon", self.ROLES)
        self.assertTrue(c["lines_on"])
        self.assertEqual(tuple(round(x * 255) for x in c["line"]), (0xff, 0x2a, 0x6d))
        self.assertLess(max(c["light"]), 0.12)
        self.assertEqual(core.hex_colour(c["label"]), "#ff2a6d")  # (the letters in neon too)

    def test_part_colours_follow_their_tone(self):
        c = core.colours("dark", self.ROLES)
        mod = model("right")
        self.assertEqual(core.part_colour(mod.part("trigger"), c), c["light"])
        self.assertEqual(core.part_colour(mod.part("primary"), c), c["dark"])

    def test_texture_recoloured_by_its_tones(self):
        tones = {"light": [226, 226, 226], "dark": [35, 35, 35], "label": [163, 170, 177]}
        c = core.colours("dark", self.ROLES)
        table = [(226, 226, 226), (35, 35, 35), (163, 170, 177), (130, 130, 130), (99, 102, 106), (0, 0, 0)]
        out = core.texture_table(table, tones, c)
        as255 = lambda rgb: tuple(int(round(v * 255)) for v in rgb)  # noqa: E731
        self.assertEqual(out[0], as255(c["light"]))
        self.assertEqual(out[1], as255(c["dark"]))
        self.assertEqual(out[2], as255(c["label"]))
        mid = tuple((a + b) / 2.0 for a, b in zip(as255(c["light"]), as255(c["dark"])))
        self.assertTrue(all(abs(a - b) <= 2 for a, b in zip(out[3], mid)), (out[3], mid))  # (a smooth edge)
        half_label = tuple((a + b) / 2.0 for a, b in zip(as255(c["label"]), as255(c["dark"])))
        self.assertTrue(all(abs(a - b) <= 3 for a, b in zip(out[4], half_label)), (out[4], half_label))
        self.assertEqual(out[5], as255(c["dark"]))  # (darker than the dark face: the dark face)
        self.assertEqual(core.texture_table(table, tones, core.colours("light", self.ROLES))[:3],
                         [(226, 226, 226), (35, 35, 35), (163, 170, 177)])  # (Light: as Meta made it)

    def test_printed_buttons(self):
        # the parts with a print on them: A / B, X / Y and the left one's menu button
        self.assertEqual([p.name for p in model("right").parts if core.printed(p)], ["primary", "secondary"])
        self.assertEqual([p.name for p in model("left").parts if core.printed(p)], ["primary", "secondary", "menu"])

    def test_letters_readable_when_lit(self):
        # Luca (2026-12-14): a lit button was "opaque ... it makes it very hard to see what
        # buttons it is": lit, its face glows and its letter stands out against it
        tones = {"light": [226, 226, 226], "dark": [35, 35, 35], "label": [163, 170, 177]}
        table = [(226, 226, 226), (35, 35, 35), (163, 170, 177)]
        lum = lambda rgb: (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255.0  # noqa: E731
        for look in ("dark", "light", "neon"):
            c = core.colours(look, self.ROLES)
            rest = core.texture_table(table, tones, c)
            for level in (core.TOUCHED, core.PRESSED):
                out = core.texture_table(table, tones, core.lit_palette(c, level))
                face, letter = out[1], out[2]
                self.assertGreater(abs(lum(face) - lum(letter)), 0.35, (look, level, face, letter))
                self.assertNotEqual(face, rest[1], (look, level))  # (the face does light up)
            pressed = core.texture_table(table, tones, core.lit_palette(c, core.PRESSED))[1]
            touched = core.texture_table(table, tones, core.lit_palette(c, core.TOUCHED))[1]
            accent = tuple(int(round(v * 255)) for v in c["accent"])
            self.assertTrue(all(abs(a - b) <= 2 for a, b in zip(pressed, accent)), (look, pressed, accent))
            self.assertLess(sum(abs(a - b) for a, b in zip(touched, rest[1])),  # (touched: a soft glow,
                            sum(abs(a - b) for a, b in zip(pressed, rest[1])))  #  nearer its rest colour)

    def test_lit_keeps_the_accent_hue(self):
        accent = (0.25, 0.66, 0.96)
        base = (0.15, 0.15, 0.16)
        self.assertEqual(core.lit(base, accent, core.NONE), (base, (0.0, 0.0, 0.0)))
        d1, e1 = core.lit(base, accent, core.TOUCHED)
        d2, e2 = core.lit(base, accent, core.PRESSED)
        self.assertGreater(sum(e2), sum(e1))
        for d, e in ((d1, e1), (d2, e2)):
            self.assertTrue(all(a + b <= 1.0 + 1e-9 for a, b in zip(d, e)))  # (never past full: no hue shift)

    def test_clear_of_a_black_key(self):
        # The green-screen presets include black; the controller's dark face must not be keyed
        # out with it (it would turn see-through in passthrough).
        from fission180 import vr_look

        key = (0, 0, 0)
        for look in ("dark", "light", "neon"):
            c = core.colours(look, self.ROLES, key)
            for name in ("light", "dark", "label", "accent", "line"):
                rgb = tuple(int(round(v * 255)) for v in c[name])
                self.assertGreaterEqual(vr_look.distance(rgb, key), vr_look.KEY_DISTANCE - 1.0, (look, name, rgb))

    def test_clear_of_a_white_key(self):
        # ... and the Light look's white plastic must not be keyed out with a white key.
        from fission180 import vr_look

        key = (230, 230, 230)
        c = core.colours("light", self.ROLES, key)
        for name in ("light", "dark", "label"):
            rgb = tuple(int(round(v * 255)) for v in c[name])
            self.assertGreaterEqual(vr_look.distance(rgb, key), vr_look.KEY_DISTANCE - 1.0, (name, rgb))

    def test_no_key_changes_nothing(self):
        for look in ("dark", "light", "neon"):
            self.assertEqual(core.colours(look, self.ROLES, None), core.colours(look, self.ROLES), look)


if __name__ == "__main__":
    unittest.main()
