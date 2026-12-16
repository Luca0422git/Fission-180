# SPDX-License-Identifier: LGPL-2.1-or-later
"""Flat mode on Android: the "direct" / "fbo" drawing switch (flat-render.txt, F180_FLAT_RENDER) and
the fallback's failures (always back to direct, never an exception). The fallback's drawing itself
is checked with the real gl4es and OpenGL ES: tools/fission180/android/flat_fbo_check.py."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from fission180 import flat_mode  # noqa: E402
from fission180 import flat_mode_core as core  # noqa: E402


class RenderChoiceTest(unittest.TestCase):
    def test_default_is_direct(self):
        self.assertEqual(core.render_choice({}, []), (core.RENDER_DIRECT, "default"))
        self.assertEqual(core.render_choice({}, [("/x/flat-render.txt", None)]), (core.RENDER_DIRECT, "default"))

    def test_words(self):
        self.assertEqual(core.parse_render("fbo\n"), core.RENDER_FBO)
        self.assertEqual(core.parse_render("# a note\n  FBO  # the fallback\n"), core.RENDER_FBO)
        self.assertEqual(core.parse_render("direct"), core.RENDER_DIRECT)
        self.assertIsNone(core.parse_render("purple"))
        self.assertIsNone(core.parse_render(""))

    def test_environment_first_then_files_in_order(self):
        files = [("/a/flat-render.txt", None), ("/b/flat-render.txt", "fbo"), ("/c/flat-render.txt", "direct")]
        self.assertEqual(core.render_choice({}, files), (core.RENDER_FBO, "/b/flat-render.txt"))
        self.assertEqual(core.render_choice({core.RENDER_ENV: "direct"}, files),
                         (core.RENDER_DIRECT, "F180_FLAT_RENDER=direct"))
        self.assertEqual(core.render_choice({core.RENDER_ENV: "nonsense"}, files)[0], core.RENDER_FBO)

    def test_paths_are_next_to_display_txt(self):
        env = {"F180_RESULTS_DIR": "/r", "F180_FILES": "/f", "F180_USER": "/r"}
        self.assertEqual(core.render_paths(env), [os.path.join("/r", "flat-render.txt"),
                                                  os.path.join("/f", "flat-render.txt")])
        self.assertEqual([os.path.dirname(p) for p in core.render_paths(env)],
                         [os.path.dirname(p) for p in core.settings_paths(env)])

    def test_fbo_size(self):
        size = core.FboSize()
        self.assertFalse(size.needs(0, 10))
        self.assertTrue(size.needs(64, 32))
        size.made(64, 32)
        self.assertFalse(size.needs(64, 32))
        self.assertTrue(size.needs(65, 32))
        size.forget()
        self.assertTrue(size.needs(64, 32))


class FakeView:
    def __init__(self, calls):
        self.calls = calls

    def getViewer(self):
        return self

    def getSoRenderManager(self):
        return self

    def render(self, *_args):
        self.calls.append("render")


class FakeGl4es:
    def __init__(self, calls):
        self.calls = calls

    def gl4es_pre_swap(self):
        self.calls.append("pre_swap")


class FakeFbo:
    def __init__(self, calls, fail=""):
        self.calls, self.fail = calls, fail

    def begin(self, _size):
        self.calls.append("begin")
        if self.fail == "begin":
            raise RuntimeError("its framebuffer is not complete (0x8CDD)")

    def end(self):
        self.calls.append("end")
        if self.fail == "end":
            raise RuntimeError("OpenGL ES error 0x0502")

    def abandon(self):
        self.calls.append("abandon")


class PaintTest(unittest.TestCase):
    def setUp(self):
        self.saved = {k: flat_mode.STATE[k] for k in ("view", "gl4es", "gl4es_needed", "fbo", "render",
                                                       "render_said", "screen", "warned")}
        self.calls = []
        flat_mode.STATE.update(view=FakeView(self.calls), gl4es=FakeGl4es(self.calls), gl4es_needed=True,
                               screen=None, warned=set())

    def tearDown(self):
        flat_mode.STATE.update(self.saved)

    def test_direct_is_todays_path(self):
        flat_mode.STATE.update(fbo=None, render=core.RENDER_DIRECT)
        flat_mode._paint()
        self.assertEqual(self.calls, ["render", "pre_swap"])

    def test_fbo_wraps_the_render(self):
        flat_mode.STATE.update(fbo=FakeFbo(self.calls), render=core.RENDER_FBO)
        flat_mode._paint()
        self.assertEqual(self.calls, ["begin", "render", "pre_swap", "end"])

    def test_a_failing_begin_draws_directly_from_then_on(self):
        flat_mode.STATE.update(fbo=FakeFbo(self.calls, fail="begin"), render=core.RENDER_FBO)
        with mock.patch.object(flat_mode, "warn") as warned:
            flat_mode._paint()
            flat_mode._paint()
        self.assertEqual(self.calls, ["begin", "abandon", "render", "pre_swap", "render", "pre_swap"])
        self.assertIsNone(flat_mode.STATE["fbo"])
        self.assertEqual(flat_mode.STATE["render"], core.RENDER_DIRECT)
        self.assertIn("failed", flat_mode.STATE["render_said"])
        self.assertEqual(warned.call_count, 1)

    def test_a_failing_copy_draws_directly_from_then_on(self):
        flat_mode.STATE.update(fbo=FakeFbo(self.calls, fail="end"), render=core.RENDER_FBO)
        with mock.patch.object(flat_mode, "warn"):
            flat_mode._paint()
            flat_mode._paint()
        self.assertEqual(self.calls, ["begin", "render", "pre_swap", "end", "abandon", "render", "pre_swap"])
        self.assertIsNone(flat_mode.STATE["fbo"])

    def test_no_fallback_without_gl4es(self):  # (a PC, the pretend phone: desktop OpenGL)
        flat_mode.STATE.update(gl4es=None, gl4es_needed=False, fbo=FakeFbo(self.calls), render=core.RENDER_FBO)
        flat_mode._paint()
        self.assertEqual(self.calls, ["render"])


class ChooseTest(unittest.TestCase):
    def setUp(self):
        self.saved = {k: flat_mode.STATE[k] for k in ("fbo", "render", "render_said")}

    def tearDown(self):
        flat_mode.STATE.update(self.saved)

    def test_default_direct_makes_nothing(self):
        env = {k: v for k, v in os.environ.items() if k not in (core.RENDER_ENV,) + core.SETTINGS_DIRS}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(flat_mode, "_FboPath", side_effect=AssertionError("not made")):
            flat_mode._choose_render(object(), lambda name: None)
        self.assertEqual(flat_mode.STATE["render"], core.RENDER_DIRECT)
        self.assertIsNone(flat_mode.STATE["fbo"])

    def test_the_file_chooses_fbo(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "flat-render.txt"), "w", encoding="utf-8") as handle:
                handle.write("fbo\n")
            env = {k: v for k, v in os.environ.items() if k not in (core.RENDER_ENV,) + core.SETTINGS_DIRS}
            env["F180_RESULTS_DIR"] = folder
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(flat_mode, "_FboPath", return_value="made") as made, \
                    mock.patch.object(flat_mode, "log"):
                flat_mode._choose_render("gl4es", "lookup")
        made.assert_called_once_with("gl4es", "lookup")
        self.assertEqual(flat_mode.STATE["render"], core.RENDER_FBO)
        self.assertEqual(flat_mode.STATE["fbo"], "made")

    def test_a_fallback_that_cannot_start_leaves_direct(self):
        with mock.patch.dict(os.environ, {core.RENDER_ENV: "fbo"}), \
                mock.patch.object(flat_mode, "warn") as warned:
            flat_mode._choose_render(object(), lambda name: None)  # (no real OpenGL ES functions)
        self.assertEqual(flat_mode.STATE["render"], core.RENDER_DIRECT)
        self.assertIsNone(flat_mode.STATE["fbo"])
        self.assertIn("could not start", flat_mode.STATE["render_said"])
        self.assertEqual(warned.call_count, 1)


if __name__ == "__main__":
    unittest.main()
