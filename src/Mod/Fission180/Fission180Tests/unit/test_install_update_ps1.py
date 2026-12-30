# SPDX-License-Identifier: LGPL-2.1-or-later
"""tools/fission180/install_update.ps1 -Quiet (what "Update now" starts after Fission 180 quits), run
against a fake Fission 180 folder with PowerShell 7 (pwsh, on GitHub's Linux runners; skipped where
there is none). The real Windows PowerShell 5.1 runs the same steps in the "update script" job
of .github/workflows/fission180-tests.yml. The fake program is a tiny shell script named
Fission180.exe that leaves a marker when it is started again."""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = os.path.abspath(os.path.join(ROOT, "..", "..", ".."))
SCRIPT = os.path.join(REPO, "tools", "fission180", "install_update.ps1")
PWSH = os.environ.get("FISSION180_PWSH") or shutil.which("pwsh")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


@unittest.skipUnless(
    PWSH and os.path.isfile(SCRIPT) and sys.platform != "win32",
    "needs pwsh and the tools folder (the Windows job runs the script on Windows)",
)
class QuietUpdate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="fission180-ps1-")
        self.fake = os.path.join(self.tmp, "fake")
        self.payload = os.path.join(self.tmp, "payload")
        program = os.path.join(self.fake, "bin", "Fission180.exe")
        write(program, '#!/bin/sh\necho "started" > "$(dirname "$0")/restarted.txt"\n')
        os.chmod(program, 0o755)
        mod = os.path.join(self.fake, "Mod", "Fission180")
        write(os.path.join(mod, "InitGui.py"), "old init\n")
        write(os.path.join(mod, "fission180", "a_first.py"), "OLD\n")
        write(os.path.join(mod, "fission180", "old_only.py"), "only in the old version\n")
        write(os.path.join(self.payload, "Fission180", "InitGui.py"), "new init\n")
        write(os.path.join(self.payload, "Fission180", "fission180", "a_first.py"), "NEW\n")
        write(os.path.join(self.payload, "Fission180", "fission180", "zz_new.py"), "brand new\n")
        shutil.copy(SCRIPT, self.payload)
        self.mod = mod

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_script(self, *args, wait_for=None):
        """Run the copy of the script next to the fake update; returns (exit code, output, seconds).
        wait_for: seconds a helper process (the 'Fission180' that is quitting) lives, passed as -WaitPid."""
        command = [PWSH, "-NoProfile", "-NonInteractive", "-File", os.path.join(self.payload, "install_update.ps1")]
        helper = None
        if wait_for is not None:
            helper = subprocess.Popen(["sleep", str(wait_for)])
            threading.Thread(target=helper.wait, daemon=True).start()  # (reaped at once, as Windows does)
            command += ["-WaitPid", str(helper.pid)]
        started = time.time()
        done = subprocess.run(
            command + list(args), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120
        )
        return done.returncode, done.stdout + done.stderr, time.time() - started

    def marker(self):
        return os.path.join(self.fake, "bin", "restarted.txt")

    def wait_for_marker(self):
        for _n in range(50):
            if os.path.exists(self.marker()):
                return True
            time.sleep(0.1)
        return False

    def test_the_update_waits_replaces_backs_up_and_restarts(self):
        code, out, seconds = self.run_script("-Target", self.fake + "/", "-Restart", "-Quiet", "-NoDialog", wait_for=2)
        self.assertEqual(code, 0, out)
        self.assertGreaterEqual(seconds, 1.8, "it must wait for the process to end")
        self.assertIn("Fission 180 has closed", out)
        self.assertEqual(read(os.path.join(self.mod, "InitGui.py")), "new init\n")
        self.assertEqual(read(os.path.join(self.mod, "fission180", "a_first.py")), "NEW\n")
        self.assertTrue(os.path.isfile(os.path.join(self.mod, "fission180", "zz_new.py")))
        self.assertFalse(os.path.exists(os.path.join(self.mod, "fission180", "old_only.py")), "old files go")
        backups = os.path.join(self.fake, "Fission180-backups")
        (stamp,) = os.listdir(backups)
        self.assertEqual(read(os.path.join(backups, stamp, "fission180", "a_first.py")), "OLD\n")
        self.assertTrue(os.path.isfile(os.path.join(backups, stamp, "fission180", "old_only.py")))
        self.assertTrue(self.wait_for_marker(), "Fission 180 was not started again")

    def test_the_new_files_are_compiled_and_the_backup_holds_no_bytecode(self):
        python = os.path.join(self.fake, "bin", "python.exe")
        write(python, '#!/bin/sh\nfor one in "$@"; do echo "$one" >> "$(dirname "$0")/said.txt"; done\nexit 1\n')
        os.chmod(python, 0o755)
        write(os.path.join(self.payload, "compile_bundle.py"), "# (the stand-in for Python does not read it)\n")
        write(os.path.join(self.mod, "fission180", "__pycache__", "a_first.cpython-311.pyc"), "of the old one")
        code, out, _seconds = self.run_script("-Target", self.fake + "/", "-Quiet", "-NoDialog")
        self.assertEqual(code, 0, "a compile that fails stops no update: " + out)
        said = read(os.path.join(self.fake, "bin", "said.txt")).splitlines()
        self.assertEqual(said, ["-I", os.path.join(self.payload, "compile_bundle.py"), self.fake])
        self.assertFalse(os.path.exists(os.path.join(self.mod, "fission180", "__pycache__")), "the old bytecode goes")
        backups = os.path.join(self.fake, "Fission180-backups")
        (stamp,) = os.listdir(backups)
        self.assertEqual(sorted(os.listdir(os.path.join(backups, stamp, "fission180"))), ["a_first.py", "old_only.py"])

    def old_copy(self, name, version=None, init=True):
        """A folder in Fission180-backups, as an earlier update left it."""
        folder = os.path.join(self.fake, "Fission180-backups", name)
        write(os.path.join(folder, "fission180", "a_first.py"), name)
        os.chmod(os.path.join(folder, "fission180", "a_first.py"), 0o444)  # (a read-only one goes as well)
        if version is not None:
            write(os.path.join(folder, "VERSION"), version + "\n")
        if init:
            write(os.path.join(folder, "InitGui.py"), "")
        return folder

    def copies_after_an_update(self, *args):
        """The names of the copies there before that are still there; with what the script said."""
        folder = os.path.join(self.fake, "Fission180-backups")
        before = set(os.listdir(folder))
        code, out, _seconds = self.run_script("-Target", self.fake, "-NoDialog", *(args or ("-Quiet",)))
        after = set(os.listdir(folder))
        self.assertEqual(len(after - before), 0 if code else 1, out)
        for name in after - before:
            self.assertEqual(read(os.path.join(folder, name, "fission180", "a_first.py")), "OLD\n", out)
        return code, sorted(after & before), out

    def test_the_copies_of_the_last_two_versions_stay(self):
        write(os.path.join(self.mod, "VERSION"), "7.0.4\n")
        for day, version in enumerate(("7.0.1", "7.0.2", "7.0.3"), 1):
            self.old_copy("2026010%d-120000" % day, version)
        code, left, out = self.copies_after_an_update()
        self.assertEqual((code, left), (0, ["20260103-120000"]), out)
        self.assertIn("the old copy 20260101-120000 of version 7.0.1 is removed\n", out)

    def test_two_copies_of_one_version_do_not_push_out_the_other(self):
        write(os.path.join(self.mod, "VERSION"), "7.0.3\n")  # (tried twice: the first try stopped half way)
        for day, version in enumerate(("7.0.1", "7.0.2", "7.0.2", "7.0.3"), 1):
            self.old_copy("2026010%d-120000" % day, version)
        code, left, out = self.copies_after_an_update()
        self.assertEqual((code, left), (0, ["20260102-120000", "20260103-120000", "20260104-120000"]), out)

    def test_only_its_own_copies_are_removed(self):
        """Two versions are there already, all of these are older."""
        write(os.path.join(self.mod, "VERSION"), "7.0.9\n")
        self.old_copy("20260201-120000", "7.0.8")
        kept = [
            self.old_copy("20260101-120000 the good one", "7.0.1"),  # (somebody gave it a name)
            self.old_copy("my copy", "7.0.1"),
            self.old_copy("SciForge-20260101-120000", "0.1.0"),
            self.old_copy("20260102-120000", None),
            self.old_copy("20260103-120000", ""),
            self.old_copy("20260104-120000", "7.0.1", init=False),
        ]
        outside = os.path.join(self.tmp, "outside")
        shutil.copytree(kept[0], outside)
        link = os.path.join(self.fake, "Fission180-backups", "20260105-120000")
        os.symlink(outside, link)
        gone = self.old_copy("20260106-120000", "7.0.1")
        os.symlink(outside, os.path.join(gone, "fission180", "more"))  # (the link goes, not what it leads to)
        code, left, out = self.copies_after_an_update()
        self.assertEqual(code, 0, out)
        self.assertEqual(left, sorted(["20260201-120000", "20260105-120000"] + [os.path.basename(k) for k in kept]))
        for folder in kept + [outside]:
            self.assertTrue(os.path.isfile(os.path.join(folder, "fission180", "a_first.py")), folder)

    def test_what_an_update_could_not_remove_goes_with_the_next(self):
        write(os.path.join(self.mod, "VERSION"), "7.0.4\n")
        self.old_copy("20260101-120000.removing", init=False)
        self.old_copy("20260102-120000.removing.mine", init=False)
        code, left, out = self.copies_after_an_update()
        self.assertEqual((code, left), (0, ["20260102-120000.removing.mine"]), out)

    def test_a_failed_update_removes_no_copy(self):
        write(os.path.join(self.mod, "VERSION"), "7.0.4\n")
        for day, version in enumerate(("7.0.1", "7.0.2", "7.0.3"), 1):
            self.old_copy("2026010%d-120000" % day, version)
        blocked = os.path.join(self.payload, "Fission180", "fission180", "zz_new.py")
        os.remove(blocked)
        os.symlink(os.path.join(self.tmp, "no", "such", "folder", "x.py"), blocked)
        folder = os.path.join(self.fake, "Fission180-backups")
        code, out, _seconds = self.run_script("-Target", self.fake, "-Quiet", "-NoDialog")
        self.assertEqual(code, 1, out)
        self.assertEqual(len(os.listdir(folder)), 4, out)

    def test_the_elevated_copy_says_when_the_new_version_is_in(self):
        """The one that asked for administrator rights starts Fission 180 then, before the old copies are removed."""
        write(os.path.join(self.mod, "VERSION"), "7.0.4\n")
        for day in range(1, 4):
            self.old_copy("2026010%d-120000" % day, "7.0.%d" % day)
        said = os.path.join(self.payload, "install_update.installed")
        code, _left, out = self.copies_after_an_update("-Quiet", "-Elevated")
        self.assertEqual(code, 0, out)
        backups = os.path.join(self.fake, "Fission180-backups")
        self.assertLessEqual(os.stat(said).st_mtime_ns, os.stat(backups).st_mtime_ns, "told before the first one goes")
        self.assertFalse(os.path.exists(self.marker()), "it starts nothing itself: that would run as administrator")

    def waits(self, seconds, says_after=None):
        """Wait-ForInstalled of the script, for a process that lives so long: (its answer, how long it took)."""
        said = os.path.join(self.tmp, "said")
        helper = subprocess.Popen(["sleep", str(seconds)])
        threading.Thread(target=helper.wait, daemon=True).start()
        if says_after is not None:
            threading.Timer(says_after, write, (said, "")).start()
        answer, took = self.with_function(
            "Wait-ForInstalled",
            "$ready = '%s'; $since = Get-Date\n"
            "$answer = Wait-ForInstalled %d; \"$answer $(((Get-Date) - $since).TotalSeconds)\"" % (said, helper.pid),
        )
        return answer, float(took)

    def with_function(self, name, code):
        """What `code` prints, word by word; it can call the function `name` of the script."""
        there = (
            "$tree = [System.Management.Automation.Language.Parser]::ParseFile('%s', [ref]$null, [ref]$null)\n"
            "Invoke-Expression $tree.Find({ $args[0].Name -eq '%s' }, $true).Extent.Text\n" % (SCRIPT, name)
        )
        command = [PWSH, "-NoProfile", "-Command", there + code]
        return subprocess.run(command, capture_output=True, text=True, timeout=60).stdout.split()

    def test_waiting_for_the_elevated_copy(self):
        answer, took = self.waits(30, says_after=0.0)
        self.assertEqual(answer, "True")
        self.assertLess(took, 20, "it goes on while the other one still works")

    def test_the_elevated_copy_ended_and_said_nothing(self):
        self.assertEqual(self.waits(3)[0], "False")

    def test_the_elevated_copy_has_no_exit_code_to_tell(self):
        """Windows may hand out a process whose exit code is lost: then the version in the folder says what happened."""
        new, there = os.path.join(self.payload, "Fission180"), self.mod
        write(os.path.join(new, "VERSION"), "7.0.4\n")
        asked = "Has-Installed ([pscustomobject]@{ExitCode = %s}) '%s' '%s'"

        def installed(code):
            return self.with_function("Has-Installed", asked % (code, new, there))

        self.assertEqual(installed("$null"), ["False"], "no VERSION in the folder")
        write(os.path.join(there, "VERSION"), "7.0.3\n")
        self.assertEqual(installed("$null"), ["False"], "the old version was put back")
        self.assertEqual(installed("0"), ["True"], "a code that is there counts")
        write(os.path.join(there, "VERSION"), "7.0.4\r\n")
        self.assertEqual(installed("$null"), ["True"])
        self.assertEqual(installed("1"), ["False"], "a code that is there counts")

    def test_the_old_sciforge_module_leaves_mod(self):
        # The module's name before the rename: left in Mod it would load as a second workbench.
        old = os.path.join(self.fake, "Mod", "SciForge")
        write(os.path.join(old, "InitGui.py"), "the old name's init\n")
        code, out, _seconds = self.run_script("-Target", self.fake, "-Quiet", "-NoDialog")
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(old), out)
        self.assertIn("the old SciForge module moved to", out)
        backups = os.path.join(self.fake, "Fission180-backups")
        (moved,) = [n for n in os.listdir(backups) if n.startswith("SciForge-")]
        self.assertEqual(read(os.path.join(backups, moved, "InitGui.py")), "the old name's init\n")
        self.assertEqual(read(os.path.join(self.mod, "InitGui.py")), "new init\n")

    def test_without_restart_nothing_is_started(self):
        code, out, _seconds = self.run_script("-Target", self.fake, "-Quiet", "-NoDialog")
        self.assertEqual(code, 0, out)
        time.sleep(0.5)
        self.assertFalse(os.path.exists(self.marker()))

    def test_quiet_never_asks(self):
        # no -Target: it must stop with a message, not open a folder picker or wait for Enter
        code, out, seconds = self.run_script("-Quiet", "-NoDialog")
        self.assertEqual(code, 1, out)
        self.assertIn("No -Target given", out)
        self.assertLess(seconds, 30)
        self.assertEqual(read(os.path.join(self.mod, "InitGui.py")), "old init\n")

    def test_a_failure_puts_the_old_version_back_and_does_not_restart(self):
        # a file of the new version that cannot be read (a link to nowhere): copying fails half
        # way through, after a_first.py was already replaced
        blocked = os.path.join(self.payload, "Fission180", "fission180", "zz_new.py")
        os.remove(blocked)
        os.symlink(os.path.join(self.tmp, "no", "such", "folder", "x.py"), blocked)
        code, out, _seconds = self.run_script("-Target", self.fake, "-Restart", "-Quiet", "-NoDialog")
        self.assertEqual(code, 1, out)
        self.assertIn("putting the old version back", out)
        self.assertEqual(read(os.path.join(self.mod, "InitGui.py")), "old init\n")
        self.assertEqual(read(os.path.join(self.mod, "fission180", "a_first.py")), "OLD\n")
        self.assertTrue(os.path.isfile(os.path.join(self.mod, "fission180", "old_only.py")))
        self.assertFalse(os.path.exists(os.path.join(self.mod, "fission180", "zz_new.py")))
        time.sleep(0.5)
        self.assertFalse(os.path.exists(self.marker()), "a failed update must not restart Fission 180")

    def test_brackets_in_the_name_and_another_fission180_next_door(self):
        # [ ] are a pattern for PowerShell; ".../fake [new]-beta" starts like ".../fake [new]"
        target = os.path.join(self.tmp, "fake [new] Pièce")
        os.rename(self.fake, target)
        beside = os.path.join(target + "-beta", "bin", "Fission180")
        os.makedirs(os.path.dirname(beside))
        shutil.copy(shutil.which("sleep"), beside)
        other = subprocess.Popen([beside, "60"])
        try:
            code, out, _s = self.run_script("-Target", target, "-Restart", "-Quiet", "-NoDialog")
            self.assertEqual(code, 0, out)
            self.assertIsNone(other.poll(), "the other Fission 180 was stopped")
        finally:
            other.kill()
            other.wait()
        self.assertEqual(read(os.path.join(target, "Mod", "Fission180", "InitGui.py")), "new init\n")
        self.fake = target
        self.assertTrue(self.wait_for_marker(), "Fission 180 was not started again")

    def test_a_folder_that_is_not_fission180_changes_nothing(self):
        empty = os.path.join(self.tmp, "nothing")
        os.makedirs(empty)
        code, out, _seconds = self.run_script("-Target", empty, "-Quiet", "-NoDialog")
        self.assertEqual(code, 1, out)
        self.assertEqual(os.listdir(empty), [])

    def test_run_installer_waits_then_starts_it(self):
        installer = os.path.join(self.tmp, "Fission180-installer.exe")
        write(installer, '#!/bin/sh\necho "installer ran" > "%s"\n' % os.path.join(self.tmp, "installer.txt"))
        os.chmod(installer, 0o755)
        code, out, seconds = self.run_script("-RunInstaller", installer, "-Quiet", "-NoDialog", wait_for=2)
        self.assertEqual(code, 0, out)
        self.assertGreaterEqual(seconds, 1.8)
        for _n in range(50):
            if os.path.exists(os.path.join(self.tmp, "installer.txt")):
                break
            time.sleep(0.1)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "installer.txt")))
        self.assertEqual(read(os.path.join(self.mod, "InitGui.py")), "old init\n", "the module is not touched")

    def test_run_installer_that_is_missing_fails(self):
        code, out, _seconds = self.run_script("-RunInstaller", os.path.join(self.tmp, "nope.exe"), "-Quiet", "-NoDialog")
        self.assertEqual(code, 1, out)
        self.assertIn("The installer is not there", out)

    def test_a_process_that_is_already_gone_does_not_hold_it_up(self):
        code, out, seconds = self.run_script("-Target", self.fake, "-Quiet", "-NoDialog", "-WaitPid", "999999")
        self.assertEqual(code, 0, out)
        self.assertLess(seconds, 20)


if __name__ == "__main__":
    unittest.main()
