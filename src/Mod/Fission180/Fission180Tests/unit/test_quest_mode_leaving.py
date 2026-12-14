# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quest mode (fission180/quest_mode.py) leaving Fission without losing work, with stand-ins for Qt,
FreeCAD, versions_ui and the VR module:
- Fission leaves the front (Qt's application state: Android's pause / stop): the recovery copies
  and FreeCAD's settings are written at once, each part on its own;
- the Quest asks Fission to quit (OpenXR's EXITING, the VR module's exit_asked()): VR is not
  started again, every changed design's copy is written (even while a command runs) and kept,
  the designs close without a question, Fission quits;
- the application is asked to quit while nobody can answer (quest_mode_core.quit_plan): the same
  before the main window closes; while someone can, the main window closes its own way (its
  questions are VR panels);
- the ≡ menu's Close VR is Quit Fission 180: it closes the main window FreeCAD's way (never
  refused);
- start-progress.txt and vr-status.txt in the results folder (F180_RESULTS_DIR).
Runs without FreeCAD and without Qt."""

import os
import shutil
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import quest_mode  # noqa: E402
from fission180 import quest_mode_core as core  # noqa: E402

ACTIVE, INACTIVE, SUSPENDED = 4, 2, 0


class FakeRecovery:
    def __init__(self, calls, written=1, fail=False):
        self.calls, self.written, self.fail = calls, written, fail
        self.kept = False

    def save_all(self, forced=False, even_busy=False):
        self.calls.append(("save_all", forced, even_busy))
        if self.fail:
            raise RuntimeError("disk full")
        return self.written

    def keep_copies(self):
        self.calls.append("keep")
        self.kept = True


class FakeDoc:
    def __init__(self, name):
        self.Name = name


class FakeMain:
    def __init__(self, calls, accept=True):
        self.calls, self.accept, self.visible = calls, accept, True

    def isVisible(self):
        return self.visible

    def close(self):
        self.calls.append("main.close")
        if self.accept:
            self.visible = False
        return self.accept


class FakeVrView:
    def __init__(self, running=False, exiting=False):
        self._running = running
        self.XR_MODULE = types.SimpleNamespace(exit_asked=lambda: exiting)
        self.STATE = {"doc": None}

    def running(self):
        return self._running

    def status(self):
        return "a pretend headset"


class LeavingTestBase(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.logged = []
        self.warned = []
        self.saved = {}
        self.docs = {"Box": FakeDoc("Box"), "Unnamed": FakeDoc("Unnamed")}
        self.recovery = FakeRecovery(self.calls)
        self.main = FakeMain(self.calls)
        self.vr = FakeVrView()
        calls = self.calls

        app = types.ModuleType("FreeCAD")
        app.saveParameter = lambda *a: calls.append("saveParameter")
        app.listDocuments = lambda: dict(self.docs)
        app.getDocument = lambda name: self.docs.get(name)
        gui = types.ModuleType("FreeCADGui")
        gui.getMainWindow = lambda: self.main
        versions_ui = types.ModuleType("fission180.versions_ui")
        versions_ui.recovery = lambda: self.recovery

        def close_without_asking(doc):
            calls.append(("closed", doc.Name))
            self.docs.pop(doc.Name, None)

        versions_ui.close_without_asking = close_without_asking
        commands = types.ModuleType("fission180.commands")
        commands.leave_edit = lambda: calls.append("leave_edit")
        self.modules = {"FreeCAD": app, "FreeCADGui": gui, "fission180.versions_ui": versions_ui,
                        "fission180.commands": commands}
        self.saved_modules = {name: sys.modules.get(name) for name in self.modules}
        self.saved_attrs = {}
        import fission180

        for name, module in self.modules.items():
            sys.modules[name] = module
            if name.startswith("fission180."):
                short = name.split(".", 1)[1]
                self.saved_attrs[short] = getattr(fission180, short, None)
                setattr(fission180, short, module)

        QtCore = types.SimpleNamespace(QTimer=types.SimpleNamespace(
            singleShot=lambda ms, fn: calls.append(("singleShot", ms, fn))))
        QtWidgets = types.SimpleNamespace(QApplication=types.SimpleNamespace(quit=lambda: calls.append("app.quit")))
        self.patch("_qt", lambda: (QtCore, QtWidgets))
        self.patch("_vr", lambda: self.vr)
        self.patch("log", lambda text: self.logged.append(text))
        self.patch("warn", lambda text: self.warned.append(text))
        self.patch("_warn_once", lambda what, exc: self.warned.append("%s: %s" % (what, exc)))
        self.patch("_guard_scenes", lambda: None)
        self.patch("try_start", lambda now=None: calls.append("try_start") or False)
        self.state = dict(quest_mode.STATE)
        quest_mode.STATE.update(mode=core.TEST_FAKE, checked=True, quitting=False, leaving=False, left=None,
                                exit_asked=False, app_state=None, saves=[], quit_asked=0, progress=set(),
                                restarts=core.Restarts())
        self.environ = dict(os.environ)
        os.environ.pop(core.RESULTS_ENV, None)

    def patch(self, name, value):
        self.saved.setdefault(name, getattr(quest_mode, name))
        setattr(quest_mode, name, value)

    def tearDown(self):
        for name, value in self.saved.items():
            setattr(quest_mode, name, value)
        quest_mode.STATE.clear()
        quest_mode.STATE.update(self.state)
        import fission180

        for name, module in self.saved_modules.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
        for short, value in self.saved_attrs.items():
            if value is None:
                if hasattr(fission180, short):
                    delattr(fission180, short)
            else:
                setattr(fission180, short, value)
        os.environ.clear()
        os.environ.update(self.environ)

    def scheduled(self):
        return [c[2] for c in self.calls if isinstance(c, tuple) and c[0] == "singleShot"]


class AppStateTest(LeavingTestBase):
    def test_paused_writes_the_copies_and_the_settings(self):
        quest_mode._app_state(ACTIVE)
        self.assertEqual(self.calls, [])  # (in front: nothing to do)
        quest_mode._app_state(INACTIVE)  # Android's onPause
        self.assertEqual(self.calls, [("save_all", False, False), "saveParameter"])
        self.assertEqual(quest_mode.STATE["app_state"], INACTIVE)
        self.assertTrue(any("Fission is inactive now" in line for line in self.logged), self.logged)
        self.assertTrue(any("1 recovery copy written; FreeCAD's settings saved" in line for line in self.logged))

    def test_stopped_after_paused_writes_again(self):  # (a copy postponed at the pause comes now)
        quest_mode._app_state(INACTIVE)
        quest_mode._app_state(SUSPENDED)
        self.assertEqual([c for c in self.calls if c == "saveParameter"], ["saveParameter"] * 2)

    def test_back_in_front_writes_nothing(self):
        quest_mode._app_state(INACTIVE)
        del self.calls[:]
        quest_mode._app_state(ACTIVE)
        self.assertEqual(self.calls, [])

    def test_a_failed_copy_still_saves_the_settings(self):
        self.recovery.fail = True
        quest_mode._app_state(INACTIVE)
        self.assertIn("saveParameter", self.calls)
        self.assertEqual(len(self.warned), 1)
        self.assertTrue(self.warned[0].startswith("Quest mode: Fission is inactive: the recovery copies"))
        self.assertEqual(quest_mode.STATE["saves"][-1], ("Fission is inactive", None, True))

    def test_never_raises(self):
        self.patch("save_work", lambda why, even_busy=False: 1 / 0)
        quest_mode._app_state(INACTIVE)
        self.assertTrue(self.warned and self.warned[0].startswith("the application state"))


class ExitingTest(LeavingTestBase):
    def test_exiting_keeps_the_work_and_quits_without_restarting_vr(self):
        quest_mode.STATE["restarts"].started(0.0)
        self.vr = FakeVrView(running=False, exiting=True)
        quest_mode._watch()
        self.assertNotIn("try_start", self.calls)  # VR is not started again
        self.assertTrue(quest_mode.STATE["exit_asked"] and quest_mode.STATE["leaving"])
        # every changed design's copy (even while a command runs), kept, then the designs closed
        self.assertEqual(self.calls[:3], [("save_all", False, True), "saveParameter", "keep"])
        self.assertLess(self.calls.index("keep"), self.calls.index(("closed", "Box")))
        self.assertLess(self.calls.index("leave_edit"), self.calls.index(("closed", "Box")))
        self.assertIn(("closed", "Unnamed"), self.calls)
        self.assertEqual(self.docs, {})
        self.assertEqual(self.scheduled(), [quest_mode._quit_app])  # then Fission quits
        quest_mode._quit_app()
        self.assertIn("app.quit", self.calls)
        self.assertEqual(quest_mode.STATE["left"]["failed"], [])
        self.assertEqual(quest_mode.STATE["restarts"].ends, 0)

    def test_the_watch_does_nothing_more_once_leaving(self):
        self.vr = FakeVrView(running=False, exiting=True)
        quest_mode._watch()
        count = len(self.calls)
        quest_mode._watch()
        quest_mode._leave("again")
        self.assertEqual(len(self.calls), count)
        self.assertNotIn("try_start", self.calls)

    def test_the_headset_leaving_still_restarts_vr(self):
        quest_mode.STATE["restarts"].started(0.0)
        self.vr = FakeVrView(running=False, exiting=False)
        quest_mode._watch()
        self.assertIn("try_start", self.calls)
        self.assertFalse(quest_mode.STATE["leaving"])
        self.assertNotIn("keep", self.calls)

    def test_try_start_refuses_while_leaving(self):
        quest_mode.STATE["leaving"] = True
        started = []
        self.vr.start = lambda: started.append(1) or True
        self.vr.available = lambda: True
        self.assertFalse(self.saved["try_start"](now=100.0))  # (the real one)
        self.assertEqual(started, [])

    def test_a_failed_part_does_not_stop_the_others(self):
        self.recovery.keep_copies = lambda: 1 / 0
        self.vr = FakeVrView(running=False, exiting=True)
        quest_mode._watch()
        self.assertEqual(quest_mode.STATE["left"]["failed"], ["the copies kept"])
        self.assertEqual(self.docs, {})  # (still closed)
        self.assertEqual(self.scheduled(), [quest_mode._quit_app])

    def test_a_module_without_exit_asked(self):  # (an older VR module: as before, VR starts again)
        self.vr.XR_MODULE = types.SimpleNamespace()
        quest_mode.STATE["restarts"].started(0.0)
        quest_mode._watch()
        self.assertIn("try_start", self.calls)


class QuitAskedTest(LeavingTestBase):
    def test_someone_can_answer_the_main_window_closes_its_own_way(self):
        self.vr = FakeVrView(running=True)
        quest_mode.STATE["app_state"] = ACTIVE
        self.assertFalse(quest_mode._quit_asked())
        self.assertEqual(self.calls, ["main.close"])  # (its questions: VR panels)
        self.assertTrue(quest_mode.STATE["quitting"])

    def test_nobody_can_answer_the_work_is_kept_first(self):
        for state, running in ((SUSPENDED, True), (ACTIVE, False)):
            with self.subTest(state=state, vr_running=running):
                del self.calls[:]
                self.docs.update(Box=FakeDoc("Box"))
                self.main.visible = True
                quest_mode.STATE.update(left=None, leaving=False, quitting=False, app_state=state)
                self.vr = FakeVrView(running=running)
                self.assertFalse(quest_mode._quit_asked())
                self.assertIn(("save_all", False, True), self.calls)
                self.assertIn("keep", self.calls)
                self.assertLess(self.calls.index(("closed", "Box")), self.calls.index("main.close"))
                self.assertTrue(quest_mode.STATE["leaving"])

    def test_refused_quit(self):
        self.vr = FakeVrView(running=True)
        self.main.accept = False
        self.assertTrue(quest_mode._quit_asked())
        self.assertFalse(quest_mode.STATE["quitting"])

    def test_after_the_main_window_closed(self):
        self.main.visible = False
        self.assertFalse(quest_mode._quit_asked())
        self.assertEqual(self.calls, [])


class QuitFromMenuTest(LeavingTestBase):
    def test_quit_closes_the_main_window_freecad_s_way(self):
        self.assertTrue(quest_mode.quit_fission())
        self.assertEqual(self.calls, ["main.close"])  # (no recovery copy kept: the person answers)
        self.assertTrue(quest_mode.STATE["quitting"])
        self.assertEqual(quest_mode.STATE["quit_asked"], 1)

    def test_a_question_open_keeps_fission_running(self):
        self.main.accept = False  # (Fission's Close dialog asks: the close waits for the answer)
        self.assertFalse(quest_mode.quit_fission())
        self.assertFalse(quest_mode.STATE["quitting"])

    def test_close_vr_quits_instead_of_being_refused(self):
        class Context:
            def close_vr(self):
                raise AssertionError("the original Close VR must not run")

        vr_view = types.SimpleNamespace(Context=Context, running=lambda: True)
        quest_mode.STATE["guarded"] = []
        quest_mode.STATE["refused"] = []
        self.patch("_guard_exits", self.saved.get("_guard_exits", quest_mode._guard_exits))
        quest_mode._guard_exits(vr_view)
        Context().close_vr()
        self.assertEqual(self.calls, ["main.close"])
        self.assertEqual(quest_mode.STATE["refused"], [])

    def test_the_menu_says_quit(self):
        from fission180 import vr_menus_core

        before = vr_menus_core.QUIT_LABEL
        try:
            self.assertIsNone(before)  # (a PC)
            quest_mode._quit_in_menu()
            self.assertEqual(vr_menus_core.QUIT_LABEL, "Quit Fission 180")
        finally:
            vr_menus_core.QUIT_LABEL = before


class ResultsFilesTest(LeavingTestBase):
    def setUp(self):
        super().setUp()
        self.folder = tempfile.mkdtemp(prefix="fission180-results-")

    def tearDown(self):
        super().tearDown()
        shutil.rmtree(self.folder, ignore_errors=True)

    def read(self, name):
        with open(os.path.join(self.folder, name), encoding="utf-8") as handle:
            return handle.read()

    def test_nothing_without_a_results_folder(self):  # (a PC)
        self.assertFalse(quest_mode._progress("Init.py"))
        self.assertFalse(quest_mode._vr_status("VR started"))

    def test_progress_and_vr_status(self):
        os.environ[core.RESULTS_ENV] = os.path.join(self.folder, "results")
        self.folder = os.environ[core.RESULTS_ENV]
        self.assertTrue(quest_mode._progress("Init.py: Quest mode on", first=True))
        self.assertTrue(quest_mode._progress_once("vr tried", "VR start tried"))
        self.assertFalse(quest_mode._progress_once("vr tried", "VR start tried"))  # (once)
        lines = self.read(core.PROGRESS_FILE).splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].endswith("Init.py: Quest mode on") and lines[1].endswith("VR start tried"))
        self.assertTrue(quest_mode._progress("a new start", first=True))  # (each start begins afresh)
        self.assertEqual(len(self.read(core.PROGRESS_FILE).splitlines()), 1)
        quest_mode._vr_status("problem: no headset")
        quest_mode._vr_status("VR started (no design in front yet)")
        self.assertTrue(self.read(core.VR_STATUS_FILE).strip().endswith("VR started (no design in front yet)"))
        self.assertEqual(len(self.read(core.VR_STATUS_FILE).splitlines()), 1)

    def test_a_folder_that_cannot_be_written_is_told_never_raised(self):
        blocker = os.path.join(self.folder, "file")
        with open(blocker, "w") as handle:
            handle.write("x")
        os.environ[core.RESULTS_ENV] = os.path.join(blocker, "results")  # (a folder inside a file)
        self.assertFalse(quest_mode._progress("Init.py"))
        self.assertFalse(quest_mode._vr_status("VR started"))
        self.assertEqual(len(self.warned), 2)


if __name__ == "__main__":
    unittest.main()
