# SPDX-License-Identifier: LGPL-2.1-or-later
"""The temporary folders of a crashed program's designs (fission180/left_folders.py)."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile

from fission180 import left_folders as left

DAY = 86400


class ClearTest(unittest.TestCase):
    def setUp(self):
        self.cache = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.cache, True)
        self.now = time.time()
        self.design = os.path.join(self.cache, "Bracket.FCStd")
        self.copy = os.path.join(self.cache, "copy.FCStd")

    def lock(self, number, program="fission180", days=400):
        path = os.path.join(self.cache, "%s_%s.lock" % (program, number))
        open(path, "w").close()
        self.age(path, days)
        return path

    def folder(self, number, days, program="fission180", saved=None, design=""):
        """A design's folder, last written so many days ago; saved: with a copy by FreeCAD's autosave of that age."""
        path = os.path.join(self.cache, "%s_Doc_6f1c-22ab_0a1b2c_%s" % (program, number))
        os.makedirs(os.path.join(path, "inner"))
        self.write(os.path.join(path, "inner", "picture.png"), b"1234", days)
        if saved is not None:
            self.write(os.path.join(path, "fc_recovery_file.fcstd"), b"56", saved)
            text = "<AutoRecovery>\n  <FileName>%s</FileName>\n</AutoRecovery>" % design
            self.write(os.path.join(path, "fc_recovery_file.xml"), text.encode("utf-8"), saved)
        for there in (os.path.join(path, "inner"), path):
            self.age(there, days)
        return path

    def age(self, path, days):
        os.utime(path, (self.now - days * DAY,) * 2)

    def write(self, path, data, days):
        with open(path, "wb") as file:
            file.write(data)
        self.age(path, days)

    def save(self, path, days):
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("Document.xml", "<Document/>")
        self.age(path, days)

    def clear(self, own=()):
        return left.clear(self.cache, "fission180", own, lambda design: self.copy, self.now)

    def test_an_old_one_of_a_program_that_is_gone_goes_and_its_lock_too(self):
        lock, folder = self.lock(77), self.folder(77, 8)
        self.assertEqual(self.clear(), (1, 4, 0))
        self.assertFalse(os.path.exists(folder) or os.path.exists(lock))

    def test_a_week_is_waited_for(self):
        lock, folder = self.lock(77), self.folder(77, 8)
        self.age(os.path.join(folder, "inner", "picture.png"), 6)  # (the newest thing in it counts)
        self.assertEqual(self.clear(), (0, 0, 0))
        self.assertTrue(os.path.exists(folder) and os.path.exists(lock))
        self.age(os.path.join(folder, "inner", "picture.png"), 8)
        self.lock(77, days=6)  # (the program started so long ago; it may have run for a while since)
        self.assertEqual(self.clear(), (0, 0, 0))

    def test_a_running_program_keeps_its_own(self):
        lock, folder = self.lock(77), self.folder(77, 30)
        hold = "import sys; from fission180 import left_folders as l; f = l._take(sys.argv[1]); print(bool(f), flush=True); sys.stdin.read()"
        root = os.path.dirname(os.path.dirname(os.path.abspath(left.__file__)))
        other = subprocess.Popen(
            [sys.executable, "-c", hold, lock], cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
        )
        try:
            self.assertEqual(other.stdout.readline().strip(), "True")
            self.assertEqual(self.clear(), (0, 0, 0))
            self.assertTrue(os.path.exists(folder))
        finally:
            other.communicate()
        self.assertEqual(self.clear()[0], 1)

    def test_what_cannot_be_told_stays(self):
        self.folder(77, 30)  # (no lock file)
        self.lock(1)
        own = [self.folder(1, 30) + "/"]  # (this program itself)
        self.lock(78, "other"), self.folder(78, 30, "other")
        os.makedirs(os.path.join(self.cache, "fission180_Doc_mine_77"))
        before = sorted(os.listdir(self.cache))
        self.assertEqual(self.clear(own), (0, 0, 0))
        self.assertEqual(sorted(os.listdir(self.cache)), before)

    def test_a_copy_that_may_be_the_only_one_stays(self):
        self.lock(77)
        self.folder(77, 20, saved=20, design=self.design)
        self.assertEqual(self.clear(), (0, 0, 1), "neither a file nor a copy of ours")
        self.save(self.design, 21)
        self.save(self.copy, 22)
        self.assertEqual(self.clear(), (0, 0, 1), "both are older")
        self.write(self.design, b"cut off", 3)
        self.assertEqual(self.clear(), (0, 0, 1), "the newer one is no whole design")

    def test_a_copy_that_is_not_the_newest_goes(self):
        for path in (self.design, self.copy):
            lock = self.lock(77)
            folder = self.folder(77, 20, saved=20, design=self.design)
            self.save(path, 19)
            self.assertEqual(self.clear()[::2], (1, 0), path)
            self.assertFalse(os.path.exists(folder) or os.path.exists(lock))
            os.remove(path)

    def test_a_design_never_saved_stays(self):
        self.lock(77)
        self.folder(77, 400, saved=400)
        self.save(self.copy, 1)
        self.assertEqual(self.clear(), (0, 0, 1))


if __name__ == "__main__":
    unittest.main()
