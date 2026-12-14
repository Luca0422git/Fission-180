# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quest mode's start-up steps (fission180/quest_mode.py at_gui_init and _launch) with stand-ins
for Qt and FreeCAD: a step that raises is told and the others still run; VR's start is scheduled
whatever fails after it; no window goes off the screen unless VR's start was scheduled and the
window hook is in (on the Quest, a failed step must never leave every window off the screen
with no VR). Runs without FreeCAD and without Qt."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import quest_mode  # noqa: E402
from fission180 import quest_mode_core as core  # noqa: E402


class Calls(list):
    def boom(self, name):
        def fn(*args, **kwargs):
            self.append(name)
            raise RuntimeError("%s broke" % name)

        return fn


class FakeSignal:
    def __init__(self, calls, name):
        self.calls, self.name = calls, name

    def connect(self, fn):
        self.calls.append((self.name, fn))


class FakeWidget:
    def __init__(self):
        self.attributes = {}

    def testAttribute(self, attribute):
        return self.attributes.get(attribute, False)

    def setAttribute(self, attribute, on=True):
        self.attributes[attribute] = on

    def isVisible(self):
        return True

    def findChildren(self, kind):
        return []


class FakeApp:
    def __init__(self, calls):
        self.calls = calls
        self.aboutToQuit = FakeSignal(calls, "aboutToQuit")
        self.filters = []

    def setAutoSipEnabled(self, on):
        self.calls.append(("autoSip", on))

    def installEventFilter(self, hook):
        self.filters.append(hook)

    def topLevelWidgets(self):
        return []


def fake_qt(calls, app):
    QtCore = types.SimpleNamespace()
    QtCore.QObject = object
    QtCore.QEvent = types.SimpleNamespace(Show=17, Resize=14, Quit=20, Hide=18)
    QtCore.QCoreApplication = FakeApp
    QtCore.Qt = types.SimpleNamespace(WA_DontShowOnScreen=103, AA_DontUseNativeDialogs=23, Popup=9)

    class QTimer:
        @staticmethod
        def singleShot(ms, fn):
            calls.append(("singleShot", ms, fn))

    QtCore.QTimer = QTimer

    class QApplication:
        @staticmethod
        def instance():
            return app

        @staticmethod
        def setAttribute(attribute, on):
            calls.append(("appAttribute", attribute, on))

    QtWidgets = types.SimpleNamespace(QApplication=QApplication)
    return QtCore, QtWidgets


class StepsTestBase(unittest.TestCase):
    def setUp(self):
        self.calls = Calls()
        self.app = FakeApp(self.calls)
        self.main = FakeWidget()
        self.warned = []
        self.saved = {}
        qt = fake_qt(self.calls, self.app)
        gui = types.ModuleType("FreeCADGui")
        gui.getMainWindow = lambda: self.main
        self.saved_modules = {"FreeCADGui": sys.modules.get("FreeCADGui")}
        sys.modules["FreeCADGui"] = gui
        self.patch("_qt", lambda: qt)
        self.patch("_warn_once", lambda what, exc: self.warned.append((what, str(exc))))
        self.patch("log", lambda text: None)
        self.patch("_hide_freecad_gl", lambda main: self.calls.append("hidden gl"))
        self.patch("_open_in_fission", lambda: self.calls.append("open in Fission"))
        self.patch("_one_gl_context", lambda: self.calls.append("one gl context"))
        self.state = dict(quest_mode.STATE)
        quest_mode.STATE.update(mode=core.TEST_FAKE, checked=True, hook=None, off_screen=0,
                                gui_steps=None, launch_steps=None, launched=False, quitting=False,
                                restarts=None, watch=None)
        quest_mode._Hook.cls = None

    def patch(self, name, value):
        self.saved.setdefault(name, getattr(quest_mode, name))
        setattr(quest_mode, name, value)

    def tearDown(self):
        for name, value in self.saved.items():
            setattr(quest_mode, name, value)
        quest_mode.STATE.clear()
        quest_mode.STATE.update(self.state)
        quest_mode._Hook.cls = None
        for name, module in self.saved_modules.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module

    def scheduled(self):
        return [c for c in self.calls if isinstance(c, tuple) and c[0] == "singleShot"]

    def off_screen(self):
        return self.main.testAttribute(103)


class AtGuiInitTest(StepsTestBase):
    def test_every_step_runs(self):
        self.assertTrue(quest_mode.at_gui_init())
        self.assertEqual(self.scheduled(), [("singleShot", 0, quest_mode._launch)])
        self.assertTrue(self.off_screen())
        self.assertEqual(len(self.app.filters), 1)
        for done in ("hidden gl", "open in Fission", "one gl context", ("autoSip", False)):
            self.assertIn(done, self.calls)
        self.assertEqual(quest_mode.STATE["gui_steps"]["failed"], [])
        self.assertEqual(self.warned, [])

    def test_a_failed_step_is_told_and_the_rest_still_run(self):
        self.app.setAutoSipEnabled = self.calls.boom("autoSip")
        self.patch("_hide_freecad_gl", self.calls.boom("hidden gl"))
        self.assertTrue(quest_mode.at_gui_init())
        self.assertEqual(len(self.scheduled()), 1)  # VR's start
        self.assertTrue(self.off_screen())
        self.assertIn("open in Fission", self.calls)
        self.assertIn("one gl context", self.calls)
        self.assertEqual(sorted(quest_mode.STATE["gui_steps"]["failed"]),
                         ["FreeCAD's hidden OpenGL widget", "the phone keyboard off"])
        self.assertEqual(len(self.warned), 2)
        self.assertTrue(all(what.startswith("at window start: ") for what, _e in self.warned))

    def test_no_window_goes_off_the_screen_without_vr_s_start(self):
        qt_core, qt_widgets = quest_mode._qt()
        qt_core.QTimer.singleShot = staticmethod(self.calls.boom("singleShot"))
        self.assertFalse(quest_mode.at_gui_init())
        self.assertFalse(self.off_screen())  # (the window stays on the screen: no VR to show it)
        self.assertEqual(self.app.filters, [])
        steps = quest_mode.STATE["gui_steps"]
        self.assertEqual(steps["failed"], ["VR's start"])
        self.assertIn("the main window off the screen", steps["skipped"])
        self.assertIn("the windows already up off the screen", steps["skipped"])
        self.assertIn("open in Fission", self.calls)  # (the others still ran)
        self.assertIn("one gl context", self.calls)

    def test_no_window_goes_off_the_screen_without_the_hook(self):
        # (the hook closes the off-screen main window at quit: without it Qt never would)
        self.app.installEventFilter = self.calls.boom("hook")
        self.assertTrue(quest_mode.at_gui_init())
        self.assertEqual(len(self.scheduled()), 1)
        self.assertFalse(self.off_screen())
        self.assertIn("the main window off the screen", quest_mode.STATE["gui_steps"]["skipped"])

    def test_off_on_a_pc(self):
        quest_mode.STATE.update(mode=None, checked=True)
        self.assertFalse(quest_mode.at_gui_init())
        self.assertEqual(self.calls, [])


class FakeVr:
    def __init__(self, calls):
        self.calls = calls
        self.LAYER_MODULES = ["vr_menus", "vr_panels", "vr_keypad", "vr_pointer"]
        self.EMPTY_START = False

    def running(self):
        return False


class LaunchTest(StepsTestBase):
    def setUp(self):
        super().setUp()
        self.vr = FakeVr(self.calls)
        self.patch("_vr", lambda: self.vr)
        self.patch("_all_windows_in_vr", lambda: self.calls.append("windows in VR"))
        self.patch("_guard_exits", lambda vr_view: self.calls.append("exits guarded"))
        self.patch("try_start", lambda now=None: self.calls.append("try_start") or False)
        self.patch("_start_watch", lambda: self.calls.append("watch"))
        self.patch("_guard_scenes", lambda: self.calls.append("guard scenes"))
        self.patch("_empty_cache_when_settled", lambda polls: self.calls.append("cache"))

    def test_every_step_runs(self):
        quest_mode._launch()
        for done in ("windows in VR", "exits guarded", "try_start", "watch", "guard scenes", "cache"):
            self.assertIn(done, self.calls)
        self.assertTrue(self.vr.EMPTY_START)
        self.assertIn("vr_keyboard", self.vr.LAYER_MODULES)
        self.assertEqual(quest_mode.STATE["launch_steps"]["failed"], [])

    def test_a_vr_hook_that_cannot_be_set_does_not_keep_vr_from_starting(self):
        self.patch("_guard_exits", self.calls.boom("exits guarded"))
        self.patch("_all_windows_in_vr", self.calls.boom("windows in VR"))
        quest_mode._launch()
        self.assertIn("try_start", self.calls)
        self.assertIn("watch", self.calls)  # (the restart watch runs too)
        self.assertEqual(sorted(quest_mode.STATE["launch_steps"]["failed"]),
                         ["VR's ways out guarded", "every window shown in VR"])
        self.assertEqual(len(self.warned), 2)

    def test_once(self):
        quest_mode._launch()
        quest_mode._launch()
        self.assertEqual(self.calls.count("try_start"), 1)


if __name__ == "__main__":
    unittest.main()
