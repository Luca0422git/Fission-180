# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's drawn controllers (fission180/vr_controller_core.py): the shipped model data
(vr_assets/controller_left.json / _right.json, made by tools/fission180/make_vr_controller.py)
loads, has every part, stays within the triangle budget, is a proper closed mirrored pair placed
in OpenXR's grip space; and the parts move and light up with the hand. Runs without FreeCAD."""

import math
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_controller_core as core  # noqa: E402
from fission180 import vr_math as m  # noqa: E402


def model(side):
    return core.load(side)


def box(points):
    xs, ys, zs = zip(*points)
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def signed_volume(part):
    v, t = part.vertices, part.triangles
    total = 0.0
    for i in range(0, len(t), 3):
        a, b, c = v[t[i]], v[t[i + 1]], v[t[i + 2]]
        total += m.dot(a, m.cross(b, c)) / 6.0
    return total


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
        start = time.perf_counter()
        for side in core.SIDES:
            mod = model(side)
            self.assertEqual(mod.side, side)
            self.assertEqual(tuple(p.name for p in mod.parts), core.PART_NAMES[side])
        self.assertLess(time.perf_counter() - start, 2.0)

    def test_triangle_budget(self):
        # Luca: "not so geometrically complex that it burns a hole into my cpu"
        for side in core.SIDES:
            total = model(side).triangle_count
            self.assertLessEqual(total, core.BUDGET, side)
            self.assertGreater(total, 4000, "a model this small would look like a few shapes put together")

    def test_arrays_fit_together(self):
        for side in core.SIDES:
            for part in model(side).parts:
                n = len(part.vertices)
                self.assertEqual(len(part.normals), n, part.name)
                self.assertEqual(len(part.triangles) % 3, 0, part.name)
                self.assertGreater(part.triangle_count, 20, part.name)
                self.assertTrue(all(0 <= i < n for i in part.triangles), part.name)
                self.assertTrue(all(abs(m.length(nv) - 1.0) < 1e-6 for nv in part.normals), part.name)
                index = part.coord_index()
                self.assertEqual(len(index), part.triangle_count * 4)
                self.assertEqual(index[3::4], [-1] * part.triangle_count)

    def test_closed_and_facing_out(self):
        """Every part is a closed solid whose triangles turn counter-clockwise seen from outside
        (positive volume; Coin draws only their front with SoShapeHints SOLID), and the vertex
        normals agree with the triangles."""
        for side in core.SIDES:
            for part in model(side).parts:
                self.assertGreater(signed_volume(part), 0.0, (side, part.name))
                v, t, nv = part.vertices, part.triangles, part.normals
                bad = 0
                for i in range(0, len(t), 3):
                    a, b, c = t[i], t[i + 1], t[i + 2]
                    tn = m.cross(m.sub(v[b], v[a]), m.sub(v[c], v[a]))
                    if m.length(tn) < 1e-14:
                        continue
                    if m.dot(tn, m.add(m.add(nv[a], nv[b]), nv[c])) < 0:
                        bad += 1
                self.assertLess(bad, part.triangle_count * 0.002 + 1, (side, part.name))

    def test_size_like_the_real_one(self):
        """About 126 x 67 x 43 mm (public figures for a Touch Plus controller)."""
        lo, hi = box(model("right").part("body").vertices)
        size = sorted(h - l for l, h in zip(lo, hi))
        self.assertTrue(0.04 < size[0] < 0.07, size)
        self.assertTrue(0.10 < size[2] < 0.14, size)

    def test_left_is_the_right_ones_mirror_image(self):
        for name in ("body", "trigger", "grip", "stick", "primary", "secondary", "thumbrest"):
            lo_r, hi_r = box(model("right").part(name).vertices)
            lo_l, hi_l = box(model("left").part(name).vertices)
            self.assertAlmostEqual(lo_l[0], -hi_r[0], places=6)
            self.assertAlmostEqual(hi_l[0], -lo_r[0], places=6)
            self.assertAlmostEqual(lo_l[1], lo_r[1], places=6)
            self.assertAlmostEqual(hi_l[2], hi_r[2], places=6)
        right_menu, left_menu = model("right").part("system"), model("left").part("menu")
        self.assertIsNone(right_menu.input)
        self.assertEqual(left_menu.input, "menu")
        self.assertEqual((model("right").part("primary").label, model("right").part("secondary").label), ("A", "B"))
        self.assertEqual((model("left").part("primary").label, model("left").part("secondary").label), ("X", "Y"))

    def test_face_layout(self):
        """Seen from above: on the right controller A and B are right of the stick, on the left
        X and Y left of it (mirrored); B / Y further forward than A / X."""
        for side, sign in (("right", 1.0), ("left", -1.0)):
            mod = model(side)

            def middle(name):
                lo, hi = box(mod.part(name).vertices)
                return tuple((a + b) / 2.0 for a, b in zip(lo, hi))

            stick, a, b = middle("stick"), middle("primary"), middle("secondary")
            self.assertGreater(sign * (a[0] - stick[0]), 0.008, side)
            self.assertGreater(sign * (b[0] - stick[0]), 0.008, side)
            self.assertLess(b[1], a[1], side)  # (-Y is forward in grip space)

    def test_held_like_the_real_one(self):
        """OpenXR's grip pose: its origin in the handle where the palm is, -Z up the handle (from
        the little finger to the thumb: the face is at -Z), +X to the right, the trigger in front
        (-Y)."""
        body = model("right").part("body").vertices
        ring = [p for p in body if abs(p[2]) < 0.004]
        lo, hi = box(ring)
        self.assertTrue(lo[0] < -0.014 and hi[0] > 0.014, (lo, hi))  # the handle round the origin
        self.assertTrue(lo[1] < -0.014 and hi[1] > 0.014, (lo, hi))
        lo, hi = box(body)
        self.assertLess(lo[2], -0.04)  # the head, above the hand
        self.assertGreater(hi[2], 0.04)  # the handle's end, below it
        face = model("right").part("primary").vertices
        self.assertLess(box(face)[1][2], -0.03)
        trig_lo, trig_hi = box(model("right").part("trigger").vertices)
        self.assertLess(trig_hi[1], -0.01)  # in front of the handle

    def test_accent_lines(self):
        for side in core.SIDES:
            lines = model(side).lines
            for name in ("rim", "wells", "belt", "end"):
                self.assertTrue(lines.get(name), (side, name))
            self.assertEqual(len(lines["wells"]), 4)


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
            self.assertAlmostEqual(pulled[0], tip[0], places=6)  # (no sideways swing)

    def test_buttons_go_in(self):
        for side in core.SIDES:
            mod = model(side)
            for name in ("primary", "secondary"):
                part = mod.part(name)
                down = core.motion(part, core.state_of(Hand(down=(name,))))[0]
                self.assertAlmostEqual(m.length(down), part.travel)
                self.assertGreater(down[2], 0.0)  # into the face (+Z: down the controller)
            small = mod.part("menu" if side == "left" else "system")
            moved = core.motion(small, core.state_of(Hand(down=("menu",))))[0]
            self.assertEqual(m.length(moved) > 0, side == "left")  # (≡ is on the left only)
            grip = mod.part("grip")
            half = core.motion(grip, core.state_of(Hand(squeeze=0.5)))[0]
            self.assertAlmostEqual(m.length(half), grip.travel * 0.5)
            # into the handle: towards its middle line
            lo, hi = box(grip.vertices)
            centre = tuple((a + b) / 2.0 for a, b in zip(lo, hi))
            inward = (-centre[0], -centre[1], 0.0)
            self.assertGreater(m.dot(m.normalized(half), m.normalized(inward)), 0.8, side)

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
        a, b, rest, stick = mod.part("primary"), mod.part("secondary"), mod.part("thumbrest"), mod.part("stick")
        state = core.state_of(Hand(down=("primary",), touched=("secondary", "thumbrest", "stick")))
        self.assertEqual(core.glow(a, state), core.PRESSED)
        self.assertEqual(core.glow(b, state), core.TOUCHED)
        self.assertEqual(core.glow(rest, state), core.TOUCHED)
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

    def test_dark_plastic_lighter_buttons(self):
        for look in ("dark", "light"):
            c = core.colours(look, self.ROLES)
            self.assertLess(max(c["body"]), 0.25, look)  # dark grey / black like the real one
            self.assertGreater(sum(c["button"]), sum(c["body"]), look)
            self.assertFalse(c["lines_on"], look)
            self.assertAlmostEqual(c["accent"][2], 0xf5 / 255.0)

    def test_neon_edges(self):
        c = core.colours("neon", self.ROLES)
        self.assertTrue(c["lines_on"])
        self.assertEqual(tuple(round(x * 255) for x in c["line"]), (0xff, 0x2a, 0x6d))
        self.assertLess(max(c["body"]), 0.12)

    def test_lit_keeps_the_accent_hue(self):
        accent = (0.25, 0.66, 0.96)
        base = (0.15, 0.15, 0.16)
        self.assertEqual(core.lit(base, accent, core.NONE), (base, (0.0, 0.0, 0.0)))
        d1, e1 = core.lit(base, accent, core.TOUCHED)
        d2, e2 = core.lit(base, accent, core.PRESSED)
        self.assertGreater(sum(e2), sum(e1))
        for d, e in ((d1, e1), (d2, e2)):
            self.assertTrue(all(a + b <= 1.0 + 1e-9 for a, b in zip(d, e)))  # (never past full: no hue shift)

    def test_letters(self):
        self.assertEqual(core.letter_colour(core.colours("neon", self.ROLES)), "#ff2a6d")
        self.assertEqual(core.letter_colour(core.colours("dark", self.ROLES)), "#b4bac2")

    def test_clear_of_a_black_key(self):
        # The green-screen presets include black; the controller's dark plastic must not be
        # keyed out with it (it would turn see-through in passthrough).
        from fission180 import vr_look

        key = (0, 0, 0)
        for look in ("dark", "light", "neon"):
            c = core.colours(look, self.ROLES, key)
            for name in ("body", "button", "rest", "accent", "line"):
                rgb = tuple(int(round(v * 255)) for v in c[name])
                self.assertGreaterEqual(vr_look.distance(rgb, key), vr_look.KEY_DISTANCE - 1.0, (look, name, rgb))
            self.assertGreaterEqual(vr_look.distance(core.letter_colour(c), key), vr_look.KEY_DISTANCE - 1.0, look)

    def test_clear_of_a_grey_key(self):
        # A light grey key against the letters and the Light look's buttons.
        from fission180 import vr_look

        key = (180, 186, 194)
        c = core.colours("dark", self.ROLES, key)
        self.assertGreaterEqual(vr_look.distance(core.letter_colour(c), key), vr_look.KEY_DISTANCE - 1.0)

    def test_no_key_changes_nothing(self):
        for look in ("dark", "light", "neon"):
            self.assertEqual(core.colours(look, self.ROLES, None), core.colours(look, self.ROLES), look)


if __name__ == "__main__":
    unittest.main()
