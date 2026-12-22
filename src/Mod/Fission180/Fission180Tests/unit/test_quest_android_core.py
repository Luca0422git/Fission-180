# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission's Android side (fission180/quest_android_core.py and quest_android.py): where designs
go on the Quest (the shared Documents folder when Fission may use it, else the app's own folder
with a notice), and the status screen shown when VR cannot start (a phone has no VR runtime; on
the Quest, VR starts that keep failing). quest_android.py is run with stand-ins for the app's
native module (BRIDGE), versions_ui, FreeCAD's settings and commands.tell. Runs without FreeCAD
and without Qt; what only a device shows (the Android views) is in the app shell's host test
(tools/fission180/android/app/activity_hosttest.sh)."""

import os
import shutil
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import fission180  # noqa: E402
from fission180 import quest_android  # noqa: E402
from fission180 import quest_android_core as core  # noqa: E402

NO_RUNTIME = "VR did not start: the headset's VR runtime did not answer (XrResult -51)"


class DesignsPlaceTest(unittest.TestCase):
    def test_shared_documents_when_access_is_given_and_it_can_be_written(self):
        env = {"F180_SHARED_DOCUMENTS": "/storage/emulated/0/Documents", "F180_ALL_FILES_ACCESS": "1"}
        asked = []
        place = core.designs_place(env, lambda folder: asked.append(folder) or True)
        self.assertEqual(place["folder"], "/storage/emulated/0/Documents/Fission 180 Designs")
        self.assertTrue(place["shared"])
        self.assertIsNone(place["notice"])
        self.assertEqual(asked, [place["folder"]])

    def test_without_all_files_access_the_app_folder_and_how_to_give_it(self):
        asked = []
        place = core.designs_place({"F180_ALL_FILES_ACCESS": "0"}, lambda folder: asked.append(folder) or True)
        self.assertFalse(place["shared"])
        self.assertIsNone(place["folder"])
        self.assertEqual(asked, [], "not even tried: without the access Android hides other apps' files")
        notice = place["notice"]
        self.assertIn("Android deletes that folder when Fission 180 is uninstalled", notice)
        self.assertIn("Settings > Apps > Fission 180 > All files access", notice)
        self.assertNotIn("adb", notice)  # (everything is done in the headset)
        self.assertNotIn("PC", notice)
        self.assertIn("no all-files access", place["why"])
        self.assertIn(core.SHARED_DOCUMENTS_DEFAULT, notice)

    def test_a_folder_that_cannot_be_written_falls_back_with_the_reason(self):
        def refuse(folder):
            raise PermissionError("Permission denied")

        place = core.designs_place({"F180_ALL_FILES_ACCESS": "1"}, refuse)
        self.assertFalse(place["shared"])
        self.assertIn("cannot be written (Permission denied)", place["why"])
        self.assertIn("Permission denied", place["notice"])
        place = core.designs_place({"F180_ALL_FILES_ACCESS": "1"}, lambda folder: False)
        self.assertFalse(place["shared"])

    def test_unknown_access_trusts_the_write_check(self):
        self.assertTrue(core.designs_place({}, lambda folder: True)["shared"])
        self.assertFalse(core.designs_place({}, lambda folder: False)["shared"])

    def test_designs_left_in_the_app_folder_are_named_never_moved(self):
        self.assertIsNone(core.designs_left_behind("/app", ["notes.txt", "a.FCBak"]))
        one = core.designs_left_behind("/app", ["a.FCStd", "x.txt"])
        self.assertTrue(one.startswith("1 design saved earlier is still in Fission's own folder (/app)"), one)
        two = core.designs_left_behind("/app", ["a.FCStd", "b.fcstd"])
        self.assertTrue(two.startswith("2 designs saved earlier are still"), two)


class VrProblemTest(unittest.TestCase):
    def test_a_phone_has_no_vr_runtime(self):
        self.assertEqual(core.vr_problem(NO_RUNTIME, False), "this device has no VR runtime (it is not a VR headset)")
        self.assertEqual(core.vr_problem("VR could not get OpenGL: no", False),
                         "this device has no VR runtime (it is not a VR headset)")

    def test_no_runtime_signs_on_an_unknown_device(self):
        for message in (NO_RUNTIME, "VR: VR did not start: the OpenXR loader would not start (xrInitializeLoaderKHR: "
                        "XrResult -2)", "XR_ERROR_RUNTIME_UNAVAILABLE"):
            self.assertEqual(core.vr_problem(message, None), "this device has no VR runtime", message)

    def test_no_module_and_other_problems(self):
        self.assertEqual(core.vr_problem("no VR module", True), "this build of Fission 180 has no VR module")
        self.assertEqual(core.vr_problem("VR did not start: the session would not begin", True),
                         "the session would not begin")
        self.assertEqual(core.vr_problem("", True), "VR did not say why")

    def test_when_one_failure_is_enough(self):
        self.assertTrue(core.shows_at_once("anything", False))
        self.assertTrue(core.shows_at_once(NO_RUNTIME, None))
        self.assertTrue(core.shows_at_once("no VR module", True))
        self.assertFalse(core.shows_at_once("VR did not start: the session would not begin", True))


class StatusScreenTest(unittest.TestCase):
    def screen(self):
        made = core.StatusScreen()
        made.version = "9.9.9"
        made.results = "/sdcard/Android/data/org.fission180.Fission180/files"
        for name in ("Python", "FreeCAD", "Fission", "Quest mode"):
            made.step(name)
        made.designs = "/storage/emulated/0/Documents/Fission 180 Designs"
        return made

    def test_a_phone_shows_it_at_the_first_failure_with_everything_the_person_needs(self):
        made = self.screen()
        text = made.failed(NO_RUNTIME, False)
        self.assertIsNotNone(text)
        self.assertTrue(text.startswith("Fission 180 9.9.9 started."), text)
        for line in ("  [x] Python", "  [x] FreeCAD", "  [x] Fission", "  [x] Quest mode", "  [!] VR",
                     "VR could not start on this device: this device has no VR runtime (it is not a VR headset).",
                     "(VR said: the headset's VR runtime did not answer (XrResult -51))",
                     "Designs: /storage/emulated/0/Documents/Fission 180 Designs",
                     "Logs: adb logcat -b all (Fission 180's lines have the tag Fission180)",
                     "Files: adb pull /sdcard/Android/data/org.fission180.Fission180/files (status-screen.txt, "
                     "install-status.txt)"):
            self.assertIn(line, text.splitlines())
        self.assertTrue(made.shown)

    def test_a_headset_waits_for_repeated_failures_and_vr_starting_hides_it(self):
        made = self.screen()
        problem = "VR did not start: the session would not begin"
        self.assertIsNone(made.failed(problem, True))
        self.assertIsNone(made.failed(problem, True))
        text = made.failed(problem, True)
        self.assertIn("VR could not start on this device: the session would not begin.", text)
        self.assertTrue(made.started(), "shown: hide it now")
        self.assertFalse(made.shown)
        self.assertFalse(made.started(), "not shown: nothing to hide")
        self.assertIsNone(made.failed(problem, True), "the count starts again after VR ran")

    def test_the_start_is_shown_only_on_a_device_that_is_not_a_headset(self):
        made = core.StatusScreen()
        made.step("Python")
        self.assertIsNone(made.starting(True))
        self.assertIsNone(made.starting(None))
        text = made.starting(False)
        self.assertIn("is starting.", text.splitlines()[0])
        self.assertIn("  [x] Python", text.splitlines())
        self.assertIn("  [ ] Fission", text.splitlines())
        self.assertIn("  [ ] VR", text.splitlines())
        self.assertIn("This device is not a VR headset", text)

    def test_notices_are_shown_once_each(self):
        made = self.screen()
        made.notice("Designs are saved in Fission's own folder.")
        made.notice("Designs are saved in Fission's own folder.")
        made.notice(None)
        text = made.failed(NO_RUNTIME, False)
        self.assertEqual(text.count("Designs are saved in Fission's own folder."), 1)

    def test_steps_once_each_in_order(self):
        made = core.StatusScreen()
        for name in ("Python", "Fission", "Python"):
            made.step(name)
        self.assertEqual(made.steps, ["Python", "Fission"])

    def test_headset_flag(self):
        self.assertTrue(core.is_headset({"F180_VR_HEADSET": "1"}))
        self.assertFalse(core.is_headset({"F180_VR_HEADSET": "0"}))
        self.assertIsNone(core.is_headset({}))


class _GlueBase(unittest.TestCase):
    """quest_android.py with stand-ins; its STATE and the environment are put back afterwards."""

    ENV = ("F180_VR_HEADSET", "F180_SHARED_DOCUMENTS", "F180_ALL_FILES_ACCESS", "F180_RESULTS_DIR")

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="f180-quest-android-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.saved_env = {name: os.environ.get(name) for name in self.ENV}
        for name in self.ENV:
            os.environ.pop(name, None)
        self.saved_state = {key: value for key, value in quest_android.STATE.items()}
        quest_android.STATE.update(screen=None, sent=None, shown=[], bridge=None, designs=None, folder=None,
                                   notices=[], told=False, warned=set())
        self.sent = []
        self.saved_bridge = quest_android.BRIDGE
        quest_android.BRIDGE = lambda text: self.sent.append(text) or True
        self.logged = []
        self.saved_log = (quest_android.log, quest_android.warn)
        quest_android.log = lambda text: self.logged.append(("log", text))
        quest_android.warn = lambda text: self.logged.append(("warn", text))

    def tearDown(self):
        quest_android.BRIDGE = self.saved_bridge
        quest_android.log, quest_android.warn = self.saved_log
        quest_android.STATE.clear()
        quest_android.STATE.update(self.saved_state)
        for name, value in self.saved_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


class StatusGlueTest(_GlueBase):
    def test_a_phone_shows_the_start_then_why_vr_could_not_start_and_writes_the_file(self):
        os.environ.update(F180_VR_HEADSET="0", F180_RESULTS_DIR=self.tmp)
        quest_android.step("Fission")
        self.assertEqual(len(self.sent), 1)
        self.assertIn("is starting.", self.sent[0].splitlines()[0])
        self.assertIn("  [x] Fission", self.sent[0].splitlines())
        quest_android.step("Fission")
        self.assertEqual(len(self.sent), 1, "the same text is not sent again")
        quest_android.vr_failed(NO_RUNTIME)
        self.assertEqual(len(self.sent), 2)
        self.assertIn("VR could not start on this device: this device has no VR runtime", self.sent[1])
        with open(os.path.join(self.tmp, core.STATUS_FILE), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), self.sent[1])
        self.assertIn(("log", "Quest mode: the status screen shows: VR could not start on this device: this "
                              "device has no VR runtime (it is not a VR headset)."), self.logged)
        quest_android.vr_failed(NO_RUNTIME)
        self.assertEqual(len(self.sent), 2, "a failure again with the same words: nothing new to show")
        self.assertEqual(quest_android.status()["bridge"], "test")

    def test_a_headset_shows_it_after_repeated_failures_and_hides_it_when_vr_starts(self):
        os.environ.update(F180_VR_HEADSET="1", F180_RESULTS_DIR=self.tmp)
        quest_android.step("Fission")
        quest_android.step("Quest mode")
        quest_android.vr_started()
        self.assertEqual(self.sent, [], "a headset with VR running: the screen never appears")
        for _ in range(core.STATUS_AFTER_FAILURES - 1):
            quest_android.vr_failed("VR did not start: the session would not begin")
        self.assertEqual(self.sent, [])
        quest_android.vr_failed("VR did not start: the session would not begin")
        self.assertEqual(len(self.sent), 1)
        self.assertIn("the session would not begin", self.sent[0])
        quest_android.vr_started()
        self.assertEqual(self.sent[-1], "", "VR started: hidden")
        with open(os.path.join(self.tmp, core.STATUS_FILE), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "(hidden: VR is running)\n")
        quest_android.vr_started()
        self.assertEqual(len(self.sent), 2, "hidden once")

    def test_a_bridge_that_raises_never_stops_quest_mode(self):
        os.environ.update(F180_VR_HEADSET="0")

        def broken(text):
            raise RuntimeError("no activity")

        quest_android.BRIDGE = broken
        quest_android.vr_failed(NO_RUNTIME)
        quest_android.vr_failed("other words")
        warned = [text for kind, text in self.logged if kind == "warn"]
        self.assertEqual(len(warned), 1, warned)
        self.assertIn("no activity", warned[0])

    def test_without_the_app_s_module_it_only_logs(self):
        quest_android.BRIDGE = None
        os.environ.update(F180_VR_HEADSET="0")
        quest_android.vr_failed(NO_RUNTIME)
        self.assertEqual(quest_android.status()["bridge"], "none")
        self.assertTrue(any("(Android only)" in text for kind, text in self.logged), self.logged)


class _FakeVersionsUi(types.ModuleType):
    def __init__(self, standard, chosen=""):
        super().__init__("fission180.versions_ui")
        self.QUEST_DESIGNS_FOLDER = None
        self.standard = standard
        self.chosen = chosen  # the ProjectFolder setting (a folder the person chose)

    def standard_designs_folder(self):
        return self.standard

    def default_project_folder(self):
        return self.QUEST_DESIGNS_FOLDER or self.standard_designs_folder()

    def project_folder(self):
        return self.chosen or self.default_project_folder()


class DesignsGlueTest(_GlueBase):
    def setUp(self):
        super().setUp()
        self.standard = os.path.join(self.tmp, "app", "files", "Documents", "Fission 180 Designs")
        os.makedirs(self.standard)
        self.documents = os.path.join(self.tmp, "shared", "Documents")
        self.versions = _FakeVersionsUi(self.standard)
        self.told = []
        commands = types.ModuleType("fission180.commands")
        commands.tell = self.told.append
        self.modules = {"fission180.versions_ui": self.versions, "fission180.commands": commands}
        self.saved_modules = {name: sys.modules.get(name) for name in self.modules}
        self.saved_attrs = {name: getattr(fission180, name, None) for name in ("versions_ui", "commands")}
        sys.modules.update(self.modules)
        fission180.versions_ui = self.versions
        fission180.commands = commands
        self.saved_on_android = quest_android.on_android
        quest_android.on_android = lambda: True

    def tearDown(self):
        quest_android.on_android = self.saved_on_android
        for name, module in self.saved_modules.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
        for name, value in self.saved_attrs.items():
            if value is None:
                if hasattr(fission180, name):
                    delattr(fission180, name)
            else:
                setattr(fission180, name, value)
        super().tearDown()

    def env(self, access):
        return {"F180_SHARED_DOCUMENTS": self.documents, "F180_ALL_FILES_ACCESS": access}

    def test_shared_documents_with_all_files_access(self):
        shared = os.path.join(self.documents, "Fission 180 Designs")
        folder = quest_android.apply_designs_folder(self.env("1"))
        self.assertEqual(folder, shared)
        self.assertEqual(self.versions.QUEST_DESIGNS_FOLDER, shared)
        self.assertEqual(os.listdir(shared), [], "made, and the write check left nothing behind")
        self.assertEqual(quest_android.status()["notices"], [])
        self.assertIn(("log", "Quest mode: designs are saved in the shared Documents folder: %s" % shared),
                      self.logged)
        self.assertEqual(quest_android.screen().designs, shared)

    def test_without_access_the_app_folder_as_before_one_line_and_a_notice(self):
        folder = quest_android.apply_designs_folder(self.env("0"))
        self.assertEqual(folder, self.standard)
        self.assertIsNone(self.versions.QUEST_DESIGNS_FOLDER)
        self.assertFalse(os.path.exists(self.documents), "nothing written to the shared folder")
        warned = [text for kind, text in self.logged if kind == "warn"]
        self.assertEqual(len(warned), 1, warned)
        self.assertIn("designs are saved in the app's own folder", warned[0])
        notices = quest_android.status()["notices"]
        self.assertEqual(len(notices), 1)
        self.assertIn("All files access", notices[0])
        self.assertIn(notices[0], quest_android.screen().notices, "the status screen says it too")
        quest_android.vr_started()
        quest_android.vr_started()
        self.assertEqual(self.told, notices, "told once in VR (commands.tell: VR's message line)")

    def test_a_shared_folder_that_cannot_be_written(self):
        os.makedirs(os.path.dirname(self.documents))
        with open(self.documents, "w") as handle:  # (a file where the folder should be)
            handle.write("x")
        folder = quest_android.apply_designs_folder(self.env("1"))
        self.assertEqual(folder, self.standard)
        self.assertIsNone(self.versions.QUEST_DESIGNS_FOLDER)
        self.assertIn("cannot be written", quest_android.status()["notices"][0])

    def test_designs_left_in_the_app_folder_are_named(self):
        for name in ("a.FCStd", "b.FCStd", "a.FCBak"):
            with open(os.path.join(self.standard, name), "w") as handle:
                handle.write("x")
        quest_android.apply_designs_folder(self.env("1"))
        notices = quest_android.status()["notices"]
        self.assertEqual(len(notices), 1, notices)
        self.assertTrue(notices[0].startswith("2 designs saved earlier are still in Fission's own folder"), notices)
        self.assertEqual(sorted(os.listdir(self.standard)), ["a.FCBak", "a.FCStd", "b.FCStd"], "never moved")

    def test_a_folder_the_person_chose_still_wins(self):
        self.versions.chosen = os.path.join(self.tmp, "nas")
        folder = quest_android.apply_designs_folder(self.env("1"))
        self.assertEqual(folder, self.versions.chosen)
        self.assertEqual(self.versions.QUEST_DESIGNS_FOLDER, os.path.join(self.documents, "Fission 180 Designs"))

    def test_a_pc_without_the_test_s_folder_is_left_alone(self):
        quest_android.on_android = lambda: False
        self.assertIsNone(quest_android.apply_designs_folder({"F180_ALL_FILES_ACCESS": "1"}))
        self.assertIsNone(self.versions.QUEST_DESIGNS_FOLDER)


if __name__ == "__main__":
    unittest.main()
