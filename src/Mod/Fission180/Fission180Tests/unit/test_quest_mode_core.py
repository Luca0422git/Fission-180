# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission's Quest mode (fission180/quest_mode_core.py): when it is on (Android, or a PC test that
asks for it), what it changes at start, when VR is started again, what it says when a way out of
VR is refused, when it saves the work (Fission leaving the front) and how Fission ends when nobody
can answer a question, and the files a person can pull from the headset. Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import quest_mode_core as core  # noqa: E402


class Android:
    """A stand-in for the sys module of a CPython built for Android."""

    def __init__(self, level=34):
        self.level = level

    def getandroidapilevel(self):
        return self.level


class PC:
    """A stand-in for the sys module on a PC (no getandroidapilevel)."""


class Broken:
    def getandroidapilevel(self):
        raise RuntimeError("no")


class ModeTest(unittest.TestCase):
    def test_a_pc_is_not_the_quest(self):
        self.assertIsNone(core.mode({}, PC()))
        self.assertIsNone(core.android_api_level(PC()))

    def test_android_is_the_quest_whatever_the_environment(self):
        self.assertEqual(core.mode({}, Android()), core.ANDROID)
        self.assertEqual(core.mode({core.TEST_ENV: "0"}, Android()), core.ANDROID)
        self.assertEqual(core.android_api_level(Android(34)), 34)

    def test_android_detection_never_raises(self):
        self.assertEqual(core.android_api_level(Broken()), 0)
        self.assertEqual(core.mode({}, Broken()), core.ANDROID)
        self.assertIn("?", core.describe(core.ANDROID, Broken()))

    def test_this_python_is_not_android(self):
        # (the unit tests run on a PC: sys.platform is "linux" there and on Android alike)
        self.assertFalse(hasattr(sys, "getandroidapilevel"))
        self.assertIsNone(core.mode({}))

    def test_the_test_switch(self):
        for value in ("1", "true", "YES", " on ", "real"):
            self.assertEqual(core.mode({core.TEST_ENV: value}, PC()), core.TEST, value)
        for value in ("fake", "Pretend"):
            self.assertEqual(core.mode({core.TEST_ENV: value}, PC()), core.TEST_FAKE, value)
        for value in ("", "0", "no", "off", "maybe"):
            self.assertIsNone(core.mode({core.TEST_ENV: value}, PC()), value)
        self.assertEqual(core.TEST_ENV, "FISSION180_TEST_QUEST_MODE")

    def test_describe(self):
        self.assertEqual(core.describe(core.ANDROID, Android(34)), "the Quest (Android API 34)")
        self.assertIn("=1", core.describe(core.TEST))
        self.assertIn("=fake", core.describe(core.TEST_FAKE))
        self.assertEqual(core.describe(None), "off")


class StartUpTest(unittest.TestCase):
    def test_bim_and_draft_start_up_code_is_skipped(self):
        # (Tux's InitGui.py imports BIM's 38 MB icon module: skipped too)
        self.assertEqual(core.SKIPPED_GUI_ADDONS, ("BIM", "Draft", "Tux"))
        self.assertEqual(core.disabled_addons(""), "BIM;Draft;Tux")
        self.assertEqual(core.disabled_addons(None), "BIM;Draft;Tux")

    def test_disabled_addons_keeps_what_was_there_once(self):
        self.assertEqual(core.disabled_addons("Robot"), "Robot;BIM;Draft;Tux")
        self.assertEqual(core.disabled_addons("Draft;Robot;"), "Draft;Robot;BIM;Tux")
        self.assertEqual(core.disabled_addons(" BIM ; ;Tux;Draft"), "BIM;Tux;Draft")
        self.assertEqual(core.disabled_addons("X", add=()), "X")

    def test_environment_defaults_never_override_the_launcher(self):
        self.assertEqual(core.env_to_set({}), [("OPENBLAS_NUM_THREADS", "1")])
        self.assertEqual(core.env_to_set({"OPENBLAS_NUM_THREADS": "2"}), [])
        self.assertEqual(core.env_to_set({"OPENBLAS_NUM_THREADS": " "}), [("OPENBLAS_NUM_THREADS", "1")])

    def test_cache_chars(self):
        cache = {
            "a.py": (10, 0.0, ["abc\n", "de\n"], "a.py"),
            "b.py": (5, 0.0, ["12345"], "b.py"),
            "lazy": (lambda: None,),
            "odd": None,
        }
        self.assertEqual(core.cache_chars(cache), 4 + 3 + 5)
        self.assertEqual(core.cache_chars({}), 0)


class RestartsTest(unittest.TestCase):
    def test_a_first_start_is_due_at_once(self):
        r = core.Restarts()
        self.assertTrue(r.due(0.0))
        self.assertEqual(r.delay(), 0.0)

    def test_failures_back_off_and_repeat_the_last_delay(self):
        r = core.Restarts(delays=(0.0, 1.0, 2.0, 4.0))
        now = 100.0
        waits = []
        for _ in range(6):
            r.failed(now, "no runtime")
            waits.append(r.next_at - now)
            self.assertFalse(r.due(now + waits[-1] - 0.01) if waits[-1] > 0 else False)
            now = r.next_at
            self.assertTrue(r.due(now))
        self.assertEqual(waits, [0.0, 1.0, 2.0, 4.0, 4.0, 4.0])

    def test_a_failure_is_told_once(self):
        r = core.Restarts()
        self.assertTrue(r.failed(0.0, "no runtime"))
        self.assertFalse(r.failed(1.0, "no runtime"))
        self.assertTrue(r.failed(2.0, "no OpenGL"))

    def test_running_is_not_due(self):
        r = core.Restarts()
        r.started(5.0)
        self.assertFalse(r.due(1000.0))
        self.assertEqual(r.starts, 1)

    def test_a_long_session_that_ends_starts_again_at_once(self):
        r = core.Restarts()
        r.failed(0.0, "x")
        r.failed(1.0, "x")
        r.started(10.0)
        r.ended(10.0 + core.RESET_AFTER_S)
        self.assertEqual(r.failures, 0)
        self.assertTrue(r.due(10.0 + core.RESET_AFTER_S))
        self.assertTrue(r.failed(80.0, "x"))  # (told again after a good run)

    def test_a_short_session_that_ends_backs_off(self):
        r = core.Restarts(delays=(0.0, 1.0, 2.0))
        r.started(0.0)
        r.ended(0.5)  # 1st in a row: at once
        self.assertTrue(r.due(0.5))
        r.started(0.5)
        r.ended(1.0)  # 2nd: a second later (no fast start / end loop)
        self.assertFalse(r.due(1.5))
        self.assertTrue(r.due(2.0))
        self.assertEqual(r.ends, 2)


class FreezesTest(unittest.TestCase):
    """When Python's long-lived objects are set aside from the garbage collector (gc.freeze):
    once the start settled, then after a design opened and stayed open for a whole look (once a
    second), given back first after one closed."""

    def test_nothing_before_the_start_settled(self):
        f = core.Freezes()
        self.assertIsNone(f.look(["A"]))
        self.assertIsNone(f.look(["A"]))
        self.assertEqual(f.count, 0)

    def test_the_start(self):
        f = core.Freezes()
        self.assertEqual(f.settled([]), core.FREEZE)
        self.assertEqual(f.count, 1)
        for _ in range(3):
            self.assertIsNone(f.look([]))  # (nothing opened since)

    def test_a_design_opened_is_set_aside_once_it_stayed_open_for_a_look(self):
        f = core.Freezes()
        f.settled([])
        self.assertIsNone(f.look(["Box"]))  # (just opened: it is still being read and shown)
        self.assertEqual(f.look(["Box"]), core.FREEZE)
        self.assertIsNone(f.look(["Box"]))  # (once)
        self.assertEqual(f.count, 2)

    def test_a_design_closed_is_given_back_first(self):
        f = core.Freezes()
        f.settled(["Box", "Case"])
        self.assertIsNone(f.look(["Case"]))
        self.assertEqual(f.look(["Case"]), core.REFREEZE)

    def test_one_closed_and_another_opened_is_given_back_too(self):
        f = core.Freezes()
        f.settled(["Box"])
        f.look(["Case"])
        self.assertEqual(f.look(["Case"]), core.REFREEZE)

    def test_waits_while_a_design_is_opened_or_recomputed(self):
        f = core.Freezes()
        f.settled([])
        f.look(["Big"])
        self.assertIsNone(f.look(["Big"], busy=True))
        self.assertIsNone(f.look(["Big"], busy=True))
        self.assertEqual(f.look(["Big"]), core.FREEZE)

    def test_a_list_still_changing_waits(self):
        f = core.Freezes()
        f.settled([])
        self.assertIsNone(f.look(["A"]))
        self.assertIsNone(f.look(["A", "B"]))  # (a second one opening: wait again)
        self.assertEqual(f.look(["B", "A"]), core.FREEZE)  # (the order does not matter)

    def test_back_to_what_was_set_aside_needs_nothing(self):
        f = core.Freezes()
        f.settled(["A"])
        f.look(["A", "B"])  # (B opened and closed again before a look saw it stay)
        self.assertIsNone(f.look(["A"]))
        self.assertIsNone(f.look(["A"]))
        self.assertEqual(f.count, 1)


class ExitsTest(unittest.TestCase):
    def test_each_way_out_is_named(self):
        for why in ("toggle", "escape"):
            text = core.exit_refused(why)
            self.assertIn(core.EXITS[why], text)
            self.assertIn("VR is the only screen", text)
            self.assertIn(core.QUIT_LABEL, text)  # (what ends Fission there)
            self.assertTrue(text.startswith("Quest: "))

    def test_close_vr_is_not_refused_it_quits(self):
        self.assertNotIn("close", core.EXITS)
        self.assertEqual(core.QUIT_LABEL, "Quit Fission 180")

    def test_an_unknown_way_out(self):
        self.assertIn("something", core.exit_refused("something"))


class Enum:
    """A stand-in for PySide's Qt.ApplicationState (an enum with .value)."""

    def __init__(self, value):
        self.value = value


ACTIVE, INACTIVE, HIDDEN, SUSPENDED = 4, 2, 1, 0


class AppStateTest(unittest.TestCase):
    """Writing the recovery copies and FreeCAD's settings when Fission leaves the front."""

    def test_values_and_names(self):
        self.assertEqual(core.app_state_value(Enum(4)), ACTIVE)
        self.assertEqual(core.app_state_value(2), INACTIVE)
        self.assertIsNone(core.app_state_value("nonsense"))
        self.assertIsNone(core.app_state_value(None))
        self.assertEqual([core.app_state_name(v) for v in (ACTIVE, INACTIVE, HIDDEN, SUSPENDED)],
                         ["active", "inactive", "hidden", "suspended"])
        self.assertEqual(core.app_state_name(Enum(2)), "inactive")
        self.assertEqual(core.app_state_name(7), "state 7")

    def test_leaving_the_front_saves(self):
        self.assertTrue(core.save_on_state(ACTIVE, INACTIVE))  # Android: onPause
        self.assertTrue(core.save_on_state(INACTIVE, SUSPENDED))  # onStop (a postponed copy, again)
        self.assertTrue(core.save_on_state(ACTIVE, HIDDEN))
        self.assertTrue(core.save_on_state(None, Enum(INACTIVE)))  # (the first change seen)

    def test_coming_back_or_no_change_does_not(self):
        self.assertFalse(core.save_on_state(INACTIVE, ACTIVE))
        self.assertFalse(core.save_on_state(None, ACTIVE))
        self.assertFalse(core.save_on_state(INACTIVE, INACTIVE))
        self.assertFalse(core.save_on_state(Enum(SUSPENDED), SUSPENDED))
        self.assertFalse(core.save_on_state(ACTIVE, "nonsense"))


class QuitPlanTest(unittest.TestCase):
    """How Fission ends when the application is asked to quit on the Quest."""

    def test_asks_while_someone_can_answer(self):
        self.assertEqual(core.quit_plan(False, True, ACTIVE), core.ASK)
        self.assertEqual(core.quit_plan(False, True, None), core.ASK)  # (no state seen: a PC test)
        self.assertEqual(core.quit_plan(False, True, Enum(ACTIVE)), core.ASK)

    def test_the_quest_asked_fission_to_quit(self):  # OpenXR's EXITING (Meta's menu > Quit)
        self.assertEqual(core.quit_plan(True, True, ACTIVE), core.KEEP)
        self.assertEqual(core.quit_plan(True, False, None), core.KEEP)

    def test_no_vr_no_one_sees_a_question(self):
        self.assertEqual(core.quit_plan(False, False, ACTIVE), core.KEEP)

    def test_fission_not_in_front(self):  # Android ending a paused / stopped Fission
        for state in (INACTIVE, HIDDEN, SUSPENDED, Enum(SUSPENDED)):
            self.assertEqual(core.quit_plan(False, True, state), core.KEEP)

    def test_copies_words(self):
        self.assertEqual(core.copies_words(1), "1 recovery copy written")
        self.assertEqual(core.copies_words(3), "3 recovery copies written")
        self.assertIn("postponed", core.copies_words(-1))
        self.assertIn("no recovery copy needed", core.copies_words(0))
        self.assertEqual(core.copies_words(None), "no recovery copy written")


class ResultsDirTest(unittest.TestCase):
    """The files a person can pull from the headset (adb pull)."""

    def test_the_results_folder(self):
        self.assertEqual(core.results_dir({core.RESULTS_ENV: "/sdcard/Android/data/x/files"}),
                         "/sdcard/Android/data/x/files")
        self.assertEqual(core.results_dir({core.RESULTS_ENV: "  /r  "}), "/r")
        self.assertIsNone(core.results_dir({}))
        self.assertIsNone(core.results_dir({core.RESULTS_ENV: ""}))
        self.assertIsNone(core.results_dir({core.RESULTS_ENV: "relative/path"}))

    def test_crash_folder_and_report_only_on_android(self):
        env = {core.RESULTS_ENV: "/r"}
        self.assertEqual(core.android_results_dir(env, Android()), "/r")
        self.assertIsNone(core.android_results_dir(env, PC()))  # (a PC test that sets it: unchanged)
        self.assertIsNone(core.android_results_dir({}, Android()))

    def test_progress_line(self):
        line = core.progress_line(0.0, "VR  started\n(no design)")
        self.assertTrue(line.endswith(" VR started (no design)\n"), line)
        self.assertEqual(line.count("\n"), 1)
        self.assertEqual(core.PROGRESS_FILE, "start-progress.txt")
        self.assertEqual(core.VR_STATUS_FILE, "vr-status.txt")


if __name__ == "__main__":
    unittest.main()


class RunStepsTest(unittest.TestCase):
    def test_a_step_that_raises_does_not_stop_the_others(self):
        ran, told = [], []

        def boom():
            raise RuntimeError("no")

        result = core.run_steps([("a", lambda: ran.append("a")), ("b", boom), ("c", lambda: ran.append("c"))],
                                lambda name, exc: told.append((name, str(exc))))
        self.assertEqual(ran, ["a", "c"])
        self.assertEqual(result, {"done": ["a", "c"], "failed": ["b"], "skipped": []})
        self.assertEqual(told, [("b", "no")])

    def test_a_step_that_needs_one_that_did_not_happen_is_skipped(self):
        ran = []

        def boom():
            raise RuntimeError("no")

        result = core.run_steps([("start", boom), ("off screen", lambda: ran.append("off"), "start"),
                                 ("other", lambda: ran.append("other"))])
        self.assertEqual(ran, ["other"])
        self.assertEqual(result["skipped"], ["off screen"])
        self.assertEqual(result["failed"], ["start"])

    def test_a_chain_of_needs(self):
        ran = []
        result = core.run_steps([("a", lambda: ran.append("a")), ("b", lambda: ran.append("b"), "a"),
                                 ("c", lambda: ran.append("c"), "b")])
        self.assertEqual(ran, ["a", "b", "c"])
        self.assertEqual(result["done"], ["a", "b", "c"])

    def test_a_raising_report_never_stops_the_steps(self):
        def boom():
            raise RuntimeError("no")

        def bad_report(name, exc):
            raise ValueError("report")

        result = core.run_steps([("a", boom), ("b", lambda: None)], bad_report)
        self.assertEqual(result["done"], ["b"])


class Widget:
    """A stand-in for a Qt widget in a chain of parents."""

    def __init__(self, cls, parent=None, window=False):
        self.cls, self.parent, self.window = cls, parent, window

    def parentWidget(self):
        return self.parent

    def isWindow(self):
        return self.window

    def inherits(self, name):
        return self.cls == name


class WindowSizeTest(unittest.TestCase):
    """The unseen window: its flat pages fill vr_home's normal screen to the pixel, on any headset."""

    def test_a_page_of_the_normal_screens_size(self):
        from fission180 import vr_home_core

        for screen in ((1920, 1080), (2064, 2208), (4128, 2208)):
            self.assertEqual(core.window_size(*screen), (core.WINDOW_W, core.WINDOW_H))
        page_h = core.WINDOW_H - 40  # (the ribbon's tab bar over it)
        self.assertAlmostEqual(core.WINDOW_W / vr_home_core.HOME_PX_PER_M, vr_home_core.HOME_MAX_W, places=2)
        self.assertAlmostEqual(page_h / vr_home_core.HOME_PX_PER_M, vr_home_core.HOME_MAX_H, places=2)

    def test_never_larger_than_the_screen(self):
        self.assertEqual(core.window_size(1280, 800), (1280, 800))


class ViewFrameTest(unittest.TestCase):
    """view_frame: the frame a 3D view's drawing widget sits in inside the main window (efficiency/
    qt-ui.md E8-06), never anything beyond the widget's window."""

    def test_a_3d_view_in_the_main_window(self):
        main = Widget("Gui::MainWindow", window=True)
        frame = Widget("QMdiSubWindow", Widget("QWidget", Widget("QMdiArea", main)))
        viewer = Widget("Gui::View3DInventorViewer", Widget("QStackedWidget", Widget("Gui::View3DInventor", frame)))
        self.assertIs(core.view_frame(Widget("QOpenGLWidget", viewer)), frame)

    def test_split_views_share_their_frame(self):
        frame = Widget("QMdiSubWindow", Widget("QMdiArea", Widget("Gui::MainWindow", window=True)))
        split = Widget("QSplitter", Widget("Gui::SplitView3DInventor", frame))
        for _ in range(2):
            self.assertIs(core.view_frame(Widget("QOpenGLWidget", Widget("Gui::View3DInventorViewer", split))), frame)

    def test_a_widget_in_a_window_of_its_own(self):
        main = Widget("Gui::MainWindow", window=True)
        frame = Widget("QMdiSubWindow", Widget("QMdiArea", main))
        dialog = Widget("QDialog", frame, window=True)  # (a window, even with a frame above it)
        self.assertIsNone(core.view_frame(Widget("QOpenGLWidget", Widget("QWidget", dialog))))
        undocked = Widget("Gui::View3DInventor", main, window=True)
        self.assertIsNone(core.view_frame(Widget("QOpenGLWidget", Widget("Gui::View3DInventorViewer", undocked))))

    def test_freecad_s_hidden_one_and_nothing(self):
        self.assertIsNone(core.view_frame(Widget("QOpenGLWidget", Widget("Gui::MainWindow", window=True))))
        self.assertIsNone(core.view_frame(Widget("QOpenGLWidget")))
        self.assertIsNone(core.view_frame(None))

    def test_the_parts_vr_never_shows(self):
        self.assertEqual(core.UNSEEN_PARTS, ("the ribbon bar", "the status bar", "the navigation bar",
                                             "the resize grips"))
        for name in (core.RIBBON_BAR, core.NAV_BAR, core.RESIZE_GRIP):
            self.assertTrue(name.startswith("Fission180"), name)


class UnseenNamesMatchTheirWidgets(unittest.TestCase):
    """The object names Quest mode looks for are the ones the widgets are given."""

    def test_names(self):
        here = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                            "fission180")
        for name, module in ((core.RIBBON_BAR, "shell.py"), (core.NAV_BAR, "navbar_ui.py"),
                             (core.RESIZE_GRIP, "titlebar_ui.py")):
            with open(os.path.join(here, module), encoding="utf-8") as f:
                self.assertIn('setObjectName("%s")' % name, f.read(), module)


class CoinWatchTest(unittest.TestCase):
    def test_pictures_in_vr_are_fine(self):
        watch = core.CoinWatch()
        self.assertFalse(watch.render(7, 7))
        self.assertFalse(watch.render(7, 7))
        self.assertEqual((watch.renders, watch.in_vr, watch.outside, watch.told), (2, 2, 0, False))

    def test_the_first_picture_outside_vr_is_told_once(self):
        watch = core.CoinWatch()
        self.assertTrue(watch.render(9, 7))  # (another context)
        self.assertFalse(watch.render(9, 7))
        self.assertFalse(watch.render(None, 7))  # (no context current)
        self.assertEqual((watch.outside, watch.first), (3, (9, 7)))

    def test_vr_not_running_or_no_context_is_outside(self):
        self.assertTrue(core.CoinWatch().render(9, None))
        self.assertTrue(core.CoinWatch().render(None, None))
        self.assertTrue(core.CoinWatch().render(None, 7))

    def test_the_line_says_where(self):
        line = core.coin_outside_vr("0x10", "0x20")
        self.assertIn("0x10", line)
        self.assertIn("0x20", line)
        self.assertIn("not VR's", line)
        self.assertIn("VR is not running", core.coin_outside_vr(None, None))
        self.assertIn("no OpenGL context current", core.coin_outside_vr(None, "0x20"))


# what GUI tests count as an error in the report view (Fission180Tests/gui/harness.py)
_ERROR_WORDS = ("error", "exception", "traceback", "failed", "invalid")


class NoPicturesTest(unittest.TestCase):
    def test_each_sentence_says_why_and_is_no_error_line(self):
        for what in core.NO_PICTURES:
            text = core.no_pictures(what)
            self.assertIn("OpenGL context", text, what)
            self.assertNotIn("%s", text, what)
            self.assertFalse(any(word in text.lower() for word in _ERROR_WORDS), (what, text))

    def test_the_ai_is_told_what_to_use(self):
        self.assertIn("renderer software", core.no_pictures("ai_screenshot"))

    def test_an_unknown_thing(self):
        self.assertIn("thing", core.no_pictures("thing"))

    def test_the_guard_line_is_no_error_line(self):
        line = core.coin_outside_vr("0x1", "0x2").lower()
        self.assertFalse(any(word in line for word in _ERROR_WORDS), line)


class AfterImportTest(unittest.TestCase):
    """The guards wrap a module once something imports it (nothing is imported early)."""

    def setUp(self):
        import tempfile

        self.folder = tempfile.mkdtemp()
        package = os.path.join(self.folder, "questpkg_after")
        os.mkdir(package)
        with open(os.path.join(package, "__init__.py"), "w") as handle:
            handle.write("")
        with open(os.path.join(package, "target.py"), "w") as handle:
            handle.write("VALUE = 1\n\ndef save():\n    return 'saved'\n")
        with open(os.path.join(package, "other.py"), "w") as handle:
            handle.write("VALUE = 2\n")
        sys.path.insert(0, self.folder)
        self.seen = []
        self.finder = core.AfterImport({"questpkg_after.target": self._after})
        sys.meta_path.insert(0, self.finder)

    def tearDown(self):
        import shutil

        sys.meta_path.remove(self.finder)
        sys.path.remove(self.folder)
        for name in [n for n in sys.modules if n.startswith("questpkg_after")]:
            del sys.modules[name]
        shutil.rmtree(self.folder, ignore_errors=True)

    def _after(self, module):
        self.seen.append(module.__name__)
        module.save = lambda: "refused"

    def test_the_module_is_wrapped_when_imported(self):
        from questpkg_after import target

        self.assertEqual(self.seen, ["questpkg_after.target"])
        self.assertEqual(target.VALUE, 1)  # (the module itself is the same)
        self.assertEqual(target.save(), "refused")

    def test_other_modules_are_left_alone(self):
        from questpkg_after import other

        self.assertEqual(other.VALUE, 2)
        self.assertEqual(self.seen, [])

    def test_a_missing_module_still_cannot_be_imported(self):
        finder = core.AfterImport({"questpkg_after.nothing": self._after})
        sys.meta_path.insert(0, finder)
        try:
            with self.assertRaises(ImportError):
                import questpkg_after.nothing  # noqa: F401
        finally:
            sys.meta_path.remove(finder)
        self.assertEqual(self.seen, [])


class QuestGlSitesTest(unittest.TestCase):
    """Every place in Fission's Python that makes an OpenGL context, makes one current, or has Coin
    draw off screen is listed in quest_mode_core.GL_SITES with what Quest mode does there: on the
    Quest only VR's context may draw Coin (gl4es keeps one OpenGL state). A new one fails here
    until it is looked at and listed (and guarded in fission180/quest_gl.py)."""

    _found = None

    def sites(self):
        if QuestGlSitesTest._found is None:  # (one walk through the source for the three tests)
            QuestGlSitesTest._found = self._sites()
        return QuestGlSitesTest._found

    def _sites(self):
        import ast

        root = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                            "fission180")
        found = {}
        for folder, _dirs, files in os.walk(root):
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(folder, name)
                rel = os.path.relpath(path, root).replace(os.sep, "/")
                with open(path, "r", encoding="utf-8") as handle:
                    tree = ast.parse(handle.read(), rel)
                self._walk(tree, [], rel, found)
        return found

    def _walk(self, node, names, rel, found):
        import ast

        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                self._walk(child, names + [child.name], rel, found)
                continue
            if isinstance(child, ast.Call):
                func = child.func
                name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
                if name in core.GL_CALLS or name in core.GL_MAKERS:
                    key = "%s:%s" % (rel, ".".join(names) or "<module>")
                    found.setdefault(key, []).append((name, child.lineno))
            self._walk(child, names, rel, found)

    def test_every_site_is_listed(self):
        found = self.sites()
        unlisted = sorted(set(found) - set(core.GL_SITES))
        self.assertEqual(unlisted, [], {k: found[k] for k in unlisted})

    def test_every_listed_site_is_still_there(self):
        gone = sorted(set(core.GL_SITES) - set(self.sites()))
        self.assertEqual(gone, [])

    def test_the_sites_found_are_the_known_kinds(self):
        found = self.sites()
        self.assertIn("saveImage", [n for n, _l in found["capture_ui.py:save"]])
        self.assertIn("QOpenGLContext", [n for n, _l in found["neon_shader.py:_render"]])
        self.assertIn("QOffscreenSurface", [n for n, _l in found["report_ui.py:_read_gl"]])


class SelfSwitchingDialogsTest(unittest.TestCase):
    """Qt's message box, error message, colour and font dialogs are not modal to Qt while they
    are up on the Quest (a closed one stayed on Qt's list of modal windows and, deleted, crashed
    Fission): which they are, and the bookkeeping that gives their modality back."""

    def test_which(self):
        kinds = {"QMessageBox": ("QMessageBox", "QDialog", "QWidget"), "QDialog": ("QDialog", "QWidget"),
                 "QFileDialog": ("QFileDialog", "QDialog", "QWidget"), "Mine": ("Mine", "QMessageBox", "QDialog"),
                 "QColorDialog": ("QColorDialog", "QDialog"), "QFontDialog": ("QFontDialog", "QDialog"),
                 "QErrorMessage": ("QErrorMessage", "QDialog"), "QInputDialog": ("QInputDialog", "QDialog")}
        switching = sorted(k for k, names in kinds.items() if core.self_switching(lambda n, names=names: n in names))
        # (a QFileDialog clears the attribute only when it may be native: never on the Quest)
        self.assertEqual(switching, ["Mine", "QColorDialog", "QErrorMessage", "QFontDialog", "QMessageBox"])

    def test_boxes_give_back_their_modality(self):
        boxes = core.Boxes()
        boxes.shown(1, "a", "window", False)
        boxes.shown(2, "b", "application", True)
        self.assertEqual(boxes.made, 2)
        self.assertEqual(boxes.top(lambda box: True), "b")  # (the newest one up)
        self.assertEqual(boxes.hidden(2), ("application", True))
        self.assertIsNone(boxes.hidden(2))  # (not one of them any more)
        self.assertEqual(boxes.top(lambda box: True), "a")
        self.assertEqual(boxes.hidden(1), ("window", False))
        self.assertIsNone(boxes.top(lambda box: True))

    def test_shown_again_is_one_entry(self):
        boxes = core.Boxes()
        boxes.shown(1, "a", "window", False)
        boxes.shown(1, "a", "application", False)
        self.assertEqual(len(boxes.up), 1)
        self.assertEqual(boxes.hidden(1), ("application", False))

    def test_gone_ones_are_forgotten(self):
        boxes = core.Boxes()
        boxes.shown(1, "kept", "window", False)
        boxes.shown(2, "deleted", "window", False)

        def alive(box):
            if box == "deleted":
                raise RuntimeError("Internal C++ object already deleted.")
            return True

        self.assertEqual(boxes.top(alive), "kept")
        self.assertEqual([k for k, *_rest in boxes.up], [1])
        self.assertIsNone(boxes.top(lambda box: False))
        self.assertEqual(boxes.up, [])
