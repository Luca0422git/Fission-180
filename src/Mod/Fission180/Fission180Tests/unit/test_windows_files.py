# SPDX-License-Identifier: LGPL-2.1-or-later
"""What Windows does differently with files and programs, checked on any system: files another
program holds (faked: Windows refuses the rename), names Windows keeps for itself, programs
that would open a black console window, slicers started through a shortcut, and git in a
project folder on a network drive (the 2026-12-21 hunt, area "windows")."""

import errno
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import data_panel_core, export, export_usd, os_files  # noqa: E402
from fission180 import scripts_core, slicer_core, update_core  # noqa: E402
from fission180 import versions as v  # noqa: E402

REAL_REPLACE = os.replace


def refused(*_args):
    raise PermissionError(errno.EACCES, "Access is denied")


class Scratch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fission180-winfiles-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        os_files.forget()
        self.addCleanup(os_files.forget)
        patches = [
            mock.patch.object(os_files, "WINDOWS", True),
            mock.patch.object(os_files, "WAITS", (0, 0, 0)),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def path(self, *names):
        return os.path.join(self.dir, *names)

    def write(self, name, text):
        with open(self.path(name), "w", encoding="utf-8") as handle:
            handle.write(text)
        return self.path(name)

    def read(self, name):
        with open(self.path(name), encoding="utf-8") as handle:
            return handle.read()


class HeldFiles(Scratch):
    """An antivirus, OneDrive or Google Drive holds a new file for a moment."""

    def test_a_file_held_for_a_moment_is_still_replaced(self):
        calls = []

        def twice_refused(src, dst):
            calls.append(src)
            if len(calls) < 3:
                refused()
            REAL_REPLACE(src, dst)

        with mock.patch("os.replace", twice_refused):
            v.atomic_write_text(self.path("a.json"), "new")
        self.assertEqual(self.read("a.json"), "new")
        self.assertEqual(os.listdir(self.dir), ["a.json"])

    def test_a_folder_that_never_lets_a_file_be_renamed(self):
        # (Luca's Documents, 2026-10-19: new files could be written there, never renamed)
        self.write("Part.FCStd", "design")
        with mock.patch("os.replace", refused):
            info = v.PlainStore(self.path("Part.FCStd")).record("first")
        self.assertEqual(info.label, "v1")
        store = v.PlainStore(self.path("Part.FCStd"))
        self.assertEqual([x.description for x in store.versions()], ["first"])
        self.assertTrue(os.path.isfile(store.path_of(info)))
        self.assertEqual(sorted(os.listdir(store.folder)), ["index.json", "v0001.FCStd"])

    def test_a_file_that_cannot_be_written_at_all_raises_and_stays(self):
        self.write("a.json", "old")
        with mock.patch("os.replace", refused), mock.patch("shutil.copyfile", refused):
            with self.assertRaises(PermissionError):
                v.atomic_write_text(self.path("a.json"), "new")
        self.assertEqual(self.read("a.json"), "old")
        self.assertEqual(os.listdir(self.dir), ["a.json"])

    def test_export_over_a_file_open_in_another_program_says_so(self):
        target = self.write("part.stl", "old")
        with mock.patch("os.replace", refused), mock.patch("shutil.copyfile", refused):
            with self.assertRaises(export.ExportError) as caught:
                with export._whole(target) as part:
                    with open(part, "w", encoding="utf-8") as handle:
                        handle.write("solid new\nendsolid new\n")  # (a whole STL, if a small one)
        self.assertIn("open in another program", str(caught.exception))
        self.assertIn("part.stl", str(caught.exception))
        self.assertEqual(self.read("part.stl"), "old")

    def test_versions_follow_a_moved_design_when_their_folder_is_held(self):
        design = self.write("Part.FCStd", "design")
        v.PlainStore(design).record("first")
        os.makedirs(self.path("Sub"))

        def no_folders(src, dst):
            if os.path.isdir(src):
                refused()
            REAL_REPLACE(src, dst)

        with mock.patch("os.replace", no_folders):
            new, _users = v.move_design(design, self.path("Sub"), use_git=False)
        self.assertEqual([x.label for x in v.PlainStore(new).versions()], ["v1"])
        self.assertFalse(os.path.exists(self.path("Part.versions")))

    def test_a_design_goes_to_another_drive(self):
        design = self.write("Part.FCStd", "design")
        v.PlainStore(design).record("first")
        os.makedirs(self.path("Drive"))

        def other_drive(src, dst):
            if ("Drive" in dst) != ("Drive" in src):
                raise OSError(errno.EXDEV, "not the same device")
            REAL_REPLACE(src, dst)

        with mock.patch("os.replace", other_drive), mock.patch("os.rename", other_drive):
            new, _users = v.move_design(design, self.path("Drive"), use_git=False)
        self.assertEqual([x.label for x in v.PlainStore(new).versions()], ["v1"])
        self.assertFalse(os.path.exists(design))


    def test_words_for_a_file_open_in_another_program(self):
        path = self.write("table.csv", "old")
        exc = PermissionError(errno.EACCES, "Permission denied", path)
        self.assertIn("table.csv could not be replaced: it is open in", os_files.problem(exc))
        gone = PermissionError(errno.EACCES, "Permission denied", self.path("no.csv"))
        self.assertEqual(os_files.problem(gone), str(gone))
        self.assertEqual(os_files.problem(ValueError("x")), "x")

    def test_a_usdz_open_in_another_program(self):
        target = self.write("a.usdz", "old")
        part = {"name": "p", "points": [(0, 0, 0), (1, 0, 0), (0, 1, 0)],
                "triangles": [(0, 1, 2)], "color": None}  # fmt: skip
        with mock.patch("os.replace", refused), mock.patch("shutil.copyfile", refused):
            with self.assertRaises(export_usd.UsdError):
                export_usd.write_usdz(target, [part])
        self.assertEqual(os.listdir(self.dir), ["a.usdz"])

    def test_a_downloaded_update_an_antivirus_reads_first(self):
        data = b"installer"
        source = self.path("source.bin")
        with open(source, "wb") as handle:
            handle.write(data)
        held = []

        def once(src, dst):
            if not held:
                held.append(1)
                refused()
            REAL_REPLACE(src, dst)

        class Answer(io.BytesIO):
            headers = {"Content-Length": str(len(data))}

        dest = self.path("new", "setup.exe")
        digest = hashlib.sha256(data).hexdigest()
        with mock.patch("os.replace", once), mock.patch.object(
            update_core, "_open", lambda *_a: Answer(data)
        ):
            status, text = update_core.download("https://example.com/setup.exe", dest, digest)
        self.assertEqual((status, text), ("ok", dest))


    def test_a_folder_shown_in_explorer_is_not_renamed(self):
        os.makedirs(self.path("Robots"))
        with mock.patch("os.replace", refused):
            with self.assertRaises(OSError) as caught:
                os_files.rename_folder(self.path("Robots"), self.path("Arms"))
        self.assertIn("File Explorer window", str(caught.exception))
        self.assertEqual(os.listdir(self.dir), ["Robots"])

    def test_a_name_too_long_for_the_system(self):
        self.assertEqual(os_files.too_long(self.dir, "Bracket", ".FCStd"), "")
        self.assertIn("too long", os_files.too_long(self.dir, "a" * 230, ".FCStd"))
        deep = os.path.join(self.dir, "x" * 100, "y" * 100)
        self.assertIn("nearer the drive", os_files.too_long(deep, "Bracket", ".FCStd"))
        with mock.patch.object(os_files, "WINDOWS", False):
            self.assertEqual(os_files.too_long(deep, "Bracket", ".FCStd"), "")
            self.assertIn("too long", os_files.too_long("/a", "é" * 120, ".FCStd"))
        design = self.write("Part.FCStd", "design")
        with self.assertRaises(v.StoreError):
            v.rename_design(design, "a" * 240)


    def test_scripts_saved_by_windows_editors(self):
        code = "word = 'Pièce'\n"
        for name, data in (
            ("plain.py", code.encode("utf-8")),
            ("notepad.py", b"\xef\xbb\xbf" + code.replace("\n", "\r\n").encode("utf-8")),
            ("ansi.py", ("# -*- coding: cp1252 -*-\n" + code).encode("cp1252")),
        ):
            with open(self.path(name), "wb") as handle:
                handle.write(data)
            space = {}
            exec(scripts_core.program_code(self.path(name)), space)
            self.assertEqual(space["word"], "Pièce", name)


class FolderOfAProgramThatEnded(Scratch):
    def test_it_is_deleted_once_windows_lets_go(self):
        folder = tempfile.mkdtemp()
        with open(os.path.join(folder, "a.brep"), "w") as handle:
            handle.write("part")
        real, tries, slept = shutil.rmtree, [], []

        def held(path, ignore_errors=False):
            tries.append(path)
            if len(tries) > 2:
                real(path, ignore_errors=ignore_errors)

        with mock.patch.object(os_files, "WINDOWS", True), mock.patch.object(
            os_files.time, "sleep", slept.append
        ), mock.patch.object(os_files.shutil, "rmtree", held):
            self.assertTrue(os_files.drop_folder(folder))
        self.assertEqual(len(slept), 2)
        self.assertFalse(os.path.isdir(folder))

    def test_a_folder_held_for_good_is_left(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        with mock.patch.object(os_files, "WINDOWS", True), mock.patch.object(
            os_files.time, "sleep"
        ), mock.patch.object(os_files.shutil, "rmtree"):
            self.assertFalse(os_files.drop_folder(folder))


class ReservedNames(unittest.TestCase):
    """CON, AUX, NUL, COM1...: devices on Windows, also with an extension (aux.stl)."""

    def test_names_windows_keeps(self):
        for name in ("con", "AUX", "Nul", "com1", "LPT9", "aux.v2", "COM1.old.part"):
            self.assertTrue(os_files.reserved(name), name)
        for name in ("Console", "auxiliary", "com", "COM10", "Bracket", "my aux", ""):
            self.assertFalse(os_files.reserved(name), name)

    def test_a_design_called_so_gets_a_usable_name(self):
        self.assertEqual(v.clean_name("CON"), "CON_")
        self.assertEqual(v.clean_name("aux.v2"), "aux_.v2")
        # (it said that a name cannot hold < > : ...)
        self.assertIn("Windows keeps", data_panel_core.name_refusal("/nowhere", "aux"))

    def test_an_exported_or_printed_body_too(self):
        self.assertEqual(export.safe_name("Aux"), "Aux_")
        self.assertEqual(slicer_core.print_name("Case", ["con"]), "con_")


class NoConsoleWindow(unittest.TestCase):
    """FreeCADCmd.exe, gmsh.exe, ccx.exe and git.exe are console programs: started from the
    window without CREATE_NO_WINDOW, Windows opens a black console for each."""

    def test_the_flag(self):
        with mock.patch.object(os_files, "WINDOWS", True):
            self.assertEqual(os_files.no_window(), {"creationflags": 0x08000000})
        with mock.patch.object(os_files, "WINDOWS", False):
            self.assertEqual(os_files.no_window(), {})

    def test_every_program_is_started_without_one(self):
        folder = os.path.join(ROOT, "fission180")
        found = 0
        for here, _dirs, names in os.walk(folder):
            for name in names:
                if not name.endswith(".py"):
                    continue
                with open(os.path.join(here, name), encoding="utf-8") as handle:
                    text = handle.read()
                for match in re.finditer(r"subprocess\.(Popen|run|call|check_\w+)\(", text):
                    depth, end = 0, match.end() - 1
                    while True:
                        depth += {"(": 1, ")": -1}.get(text[end], 0)
                        end += 1
                        if depth == 0:
                            break
                    call = text[match.start() : end]
                    before = text[max(0, match.start() - 900) : match.start()]
                    found += 1
                    if name == "neon_sound.py" or "start_new_session=True" in call:
                        continue  # (Linux only)
                    if "pass_fds=" in call:
                        continue  # (Linux only: ai/leash.py's pipe)
                    hidden = "no_window()" in call or "creationflags" in call
                    hidden = hidden or ("**kwargs" in call and "creationflags" in before)
                    self.assertTrue(hidden, "%s: %s" % (name, call))
        self.assertGreater(found, 5)


class Slicers(unittest.TestCase):
    def test_a_shortcut_is_opened_by_windows_itself(self):
        # through `cmd /c start`, a body called "Arm&Hand" cut the command in two, and a
        # black console window flashed up
        program, args = slicer_core.launch_command(
            r"C:\Desk\Cura.lnk", [r"C:\t\Arm&Hand.stl"], "win32"
        )
        self.assertEqual((program, args), (r"C:\Desk\Cura.lnk", [r"C:\t\Arm&Hand.stl"]))
        self.assertTrue(slicer_core.opened_by_windows(program, "win32"))
        self.assertTrue(slicer_core.opened_by_windows(r"C:\x.BAT", "win32"))
        self.assertFalse(slicer_core.opened_by_windows(r"C:\x.exe", "win32"))
        self.assertFalse(slicer_core.opened_by_windows("/x.lnk", "linux"))
        self.assertEqual(slicer_core.windows_arguments(args), r'"C:\t\Arm&Hand.stl"')

    def test_the_interface_size_is_not_handed_to_the_slicer(self):
        env = {"QT_SCALE_FACTOR": "0.75", "FISSION180_SET_QT_SCALE": "1", "PATH": "x"}
        self.assertEqual(os_files.program_environment(env), {"PATH": "x"})
        mine = {"QT_SCALE_FACTOR": "2", "PATH": "x"}  # (the person's own: kept)
        self.assertEqual(os_files.program_environment(mine), mine)


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class GitProjects(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fission180-wingit-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def design(self, folder, name, text):
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def two_versions(self, folder, name):
        path = self.design(folder, name, "1")
        v.store_for(path, folder).record("one")
        self.design(folder, name, "2")
        v.store_for(path, folder).record("two")
        return path

    def test_a_name_with_accents_keeps_its_versions(self):
        path = self.two_versions(self.dir, "Pièce à percer.FCStd")
        self.assertEqual(v.version_count(path, self.dir, True, v.repo_counts(self.dir)), 2)
        new = v.rename_design(path, "Größe", self.dir)
        self.assertEqual(len(v.store_for(new, self.dir).versions()), 2)

    def test_a_name_with_brackets_is_only_that_design(self):
        self.two_versions(self.dir, "a.FCStd")
        path = self.two_versions(self.dir, "[ab].FCStd")
        self.assertEqual(len(v.store_for(path, self.dir).versions()), 2)

    @unittest.skipIf(os.name == "nt", "a link needs rights on Windows")
    def test_a_project_folder_git_calls_by_another_name(self):
        # git answers \\server\share for a mapped drive (S:), as it does the real folder for
        # a link: the project was taken for "not in the repository"
        real, seen = os.path.join(self.dir, "real"), os.path.join(self.dir, "S")
        os.makedirs(real)
        os.symlink(real, seen)
        path = self.two_versions(seen, "Part.FCStd")
        self.assertTrue(v.same_path(v.repo_root(seen), seen))
        notes = []
        v.store_for(path, seen, notes=notes)
        self.assertEqual(notes, [])
        new = v.rename_design(path, "Other", seen)
        self.assertEqual(len(v.store_for(new, seen).versions()), 2)

    def test_a_folder_git_refuses_keeps_copies(self):
        # "detected dubious ownership": a NAS folder belongs to another user for Windows.
        # Every save's version went into copies, while the history looked into git: empty.
        real = v._run_git

        def dubious(args, cwd, *more, **kw):
            if "init" not in args:
                raise v.StoreError("git %s failed: detected dubious ownership" % args[0])
            return real(args, cwd, *more, **kw)

        path = self.design(self.dir, "Part.FCStd", "1")
        with mock.patch.object(v, "_run_git", dubious):
            notes = []
            store = v.store_for(path, self.dir, notes=notes)
            self.assertEqual(store.backend, "copy", notes)
            store.record("one")
            self.assertEqual(len(v.store_for(path, self.dir).versions()), 1)
        self.assertIn("dubious ownership", " ".join(notes))


@unittest.skipUnless(os.name == "nt", "Windows only")
class RealWindows(unittest.TestCase):
    """The same on a real Windows (tools/fission180/windows_unit.py)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fission180-real-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        os_files.forget()

    def test_a_file_another_program_reads_is_replaced(self):
        path = os.path.join(self.dir, "a.json")
        v.atomic_write_text(path, "old")
        with open(path, encoding="utf-8"):  # (held for the whole write)
            v.atomic_write_text(path, "new")
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "new")
        self.assertEqual(os.listdir(self.dir), ["a.json"])

    def test_a_folder_with_an_open_file_moves(self):
        design = os.path.join(self.dir, "Part.FCStd")
        v.atomic_write_text(design, "design")
        store = v.PlainStore(design)
        info = store.record("first")
        os.makedirs(os.path.join(self.dir, "Sub"))
        with open(store.path_of(info), "rb"):
            new, _users = v.move_design(design, os.path.join(self.dir, "Sub"), use_git=False)
        self.assertEqual([x.label for x in v.PlainStore(new).versions()], ["v1"])

    def test_a_console_program_gets_no_window(self):
        code = "import ctypes; print(ctypes.windll.kernel32.GetConsoleWindow())"
        done = subprocess.run(
            [sys.executable, "-c", code], stdout=subprocess.PIPE, check=True, **os_files.no_window()
        )
        self.assertEqual(done.stdout.strip(), b"0")

    def test_a_batch_file_gets_a_name_with_an_ampersand(self):
        # (what Send to Slicer does with a program picked as a shortcut or batch file)
        said, bat = os.path.join(self.dir, "said.txt"), os.path.join(self.dir, "my slicer.bat")
        with open(bat, "w", encoding="ascii", newline="") as handle:
            handle.write('@echo off\r\n(echo %1)>"%~dp0said.tmp"\r\nmove "%~dp0said.tmp" "%~dp0said.txt"\r\n')
        path = os.path.join(self.dir, "Arm&Hand 2.stl")
        os.startfile(bat, "open", slicer_core.windows_arguments([path]))
        until = time.monotonic() + 30
        while not os.path.isfile(said) and time.monotonic() < until:
            time.sleep(0.1)
        with open(said, encoding="utf-8") as handle:
            self.assertEqual(handle.read().strip().strip('"'), path)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_git_on_a_drive_letter_that_stands_for_a_folder(self):
        letter = next(c + ":" for c in "SRQPO" if not os.path.exists(c + ":\\"))
        subprocess.run(["subst", letter, self.dir], check=True)
        self.addCleanup(subprocess.run, ["subst", letter, "/d"])
        self.git_project(letter + "\\")

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_git_on_a_network_folder(self):
        drive, rest = os.path.splitdrive(self.dir)
        share = "\\\\localhost\\%s$%s" % (drive[0], rest)
        if not os.path.isdir(share):
            self.skipTest("no administrative share here")
        self.git_project(share)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_git_on_a_mapped_network_drive(self):
        drive, _rest = os.path.splitdrive(self.dir)
        letter = next(c + ":" for c in "NMLK" if not os.path.exists(c + ":\\"))
        done = subprocess.run(["net", "use", letter, "\\\\localhost\\%s$" % drive[0]])
        if done.returncode != 0:
            self.skipTest("no network drive could be mapped here")
        self.addCleanup(subprocess.run, ["net", "use", letter, "/delete", "/y"])
        self.git_project(letter + _rest)

    def git_project(self, folder):
        path = os.path.join(folder, "Pièce.FCStd")
        for text in ("1", "2"):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
            notes = []
            store = v.store_for(path, folder, notes=notes)
            store.record("version " + text)
        print("[Fission 180] %s: %s, git's top %s, %s" % (folder, store.backend, v.repo_root(folder), notes))
        self.assertEqual(len(v.store_for(path, folder).versions()), 2, notes)
        new = v.rename_design(path, "Größe", folder)
        self.assertEqual(len(v.store_for(new, folder).versions()), 2, notes)


if __name__ == "__main__":
    unittest.main()
