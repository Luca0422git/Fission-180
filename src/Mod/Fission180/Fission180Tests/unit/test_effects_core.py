# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which effects a graphics card is trusted with, what the settings remember, when effects rest
or are given up."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from fission180 import effects_core as core

ALL = set(core.EFFECTS)


def card(gl="4.6.0 NVIDIA 551.23", glsl="4.60 NVIDIA", ext=(), missing=(), texture=16384, samples=8):
    return core.what_card_can(gl, glsl, ext, missing, texture, samples)


class Card(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(core.version("4.5 (Compatibility Profile) Mesa 25.0.7"), (4, 5))
        self.assertEqual(core.version("4.6.0 - Build 31.0.101.2125"), (4, 6))
        self.assertEqual(core.version("OpenGL ES 3.2 Mesa"), (3, 2))
        self.assertEqual(core.version("OpenGL ES GLSL ES 3.20"), (3, 20))
        self.assertEqual(core.version(""), (0, 0))
        self.assertEqual(core.version(None), (0, 0))

    def test_a_usual_card_can_all(self):
        self.assertEqual(card(), {})
        self.assertEqual(card(gl="2.1 Mesa", glsl="1.20", ext=["GL_ARB_framebuffer_object"]), {})

    def test_an_old_one_cannot(self):
        self.assertEqual(set(card(gl="1.4 (2.1.0)", glsl="")), ALL)  # (Windows without a driver)
        self.assertEqual(set(card(gl="2.1 Mesa", glsl="1.20")), ALL)
        # buffers but no shaders of 1.20: smooth edges alone
        got = card(gl="2.0", glsl="1.10", ext=["GL_ARB_framebuffer_object"])
        self.assertEqual(set(got), ALL - {"samples"})
        self.assertIn("OpenGL 2.0; it needs 2.1", got["shadow"])

    def test_not_desktop_opengl(self):
        self.assertEqual(set(card(gl="OpenGL ES 3.2 Mesa", glsl="OpenGL ES GLSL ES 3.20")), ALL)
        self.assertEqual(set(card(gl="", glsl="")), ALL)

    def test_a_missing_function_is_named(self):
        self.assertIn("glBlitFramebuffer", card(missing=["glBlitFramebuffer"])["samples"])

    def test_one_sample_and_small_textures(self):
        self.assertEqual(set(card(samples=1)), {"samples"})
        self.assertEqual(set(card(texture=512)), ALL - {"samples"})


class Memory(unittest.TestCase):
    def test_marks(self):
        self.assertEqual(core.names_in("shadow,mirror"), ["shadow", "mirror"])
        self.assertEqual(core.names_in("testing"), list(core.EFFECTS))
        self.assertEqual(core.names_in("rubbish"), [])

    def test_seen_to_work_on_this_card_only(self):
        stored = core.prove("", "NVIDIA | RTX | 551", ["mirror"])
        stored = core.prove(stored, "NVIDIA | RTX | 551", ["shadow"])
        self.assertEqual(core.proved(stored, "NVIDIA | RTX | 551", ["shadow", "samples"]), ["samples"])
        self.assertEqual(core.proved(stored, "NVIDIA | RTX | 552", ["shadow"]), ["shadow"])
        self.assertEqual(core.proved("", "x", ["shadow"]), ["shadow"])

    def test_sentence(self):
        text = core.sentence(["mirror", "shadow"], "the graphics driver has no glX")
        self.assertTrue(text.startswith("Object Shadow and Ground Reflection switched off: the "))
        self.assertIn("choose it in Display Settings", text)


class Weak(unittest.TestCase):
    def frames(self, ms, views):
        budget, drawn = core.Budget(), []
        for view in views:
            go = budget.wants(view)
            drawn.append(go)
            if go:
                budget.frames += 1
                if budget.measure_now():
                    budget.spent({"shadow": ms})
        return drawn, budget

    def test_quick_card_always_draws(self):
        self.assertEqual(self.frames(2.0, range(10))[0], [True] * 10)

    def test_slow_card_rests_while_turning(self):
        # two frames to know the cost, then none while the view turns, again once it rests
        drawn, budget = self.frames(40.0, [0, 0, 0, 1, 2, 3, 3, 3])
        self.assertEqual(drawn, [True, True, True, False, False, False, True, True])
        self.assertEqual(budget.hopeless(), [])

    def test_two_cheap_ones_together_are_dear(self):
        budget = core.Budget()
        for _i in range(3):
            budget.frames += 1
            budget.spent({"shadow": 7.0, "mirror": 7.0})
        self.assertTrue(budget.slow())

    def test_compiling_is_not_the_cost(self):
        budget = core.Budget()
        for ms in (900.0, 3.0, 3.0):
            budget.frames += 1
            budget.spent({"shadow": ms})
        self.assertFalse(budget.slow())
        self.assertEqual(budget.hopeless(), [])

    def test_far_too_slow_is_given_up(self):
        # not the first picture (compiling), then three in a row
        self.assertEqual(self.frames(400.0, [0] * 3)[1].hopeless(), [])
        self.assertEqual(self.frames(400.0, [0] * 4)[1].hopeless(), [("shadow", 400.0)])
        # ten times that: at once
        self.assertEqual(self.frames(4000.0, [0] * 2)[1].hopeless(), [("shadow", 4000.0)])

    def test_one_slow_picture_is_forgiven(self):
        budget = core.Budget()
        for ms in (3.0, 3.0, 900.0, 3.0, 900.0, 3.0):
            budget.frames += 1
            if budget.measure_now():
                budget.spent({"shadow": ms})
        self.assertEqual(budget.hopeless(), [])


if __name__ == "__main__":
    unittest.main()
