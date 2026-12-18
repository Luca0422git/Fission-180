# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which design files were saved without a window (fission180/opened_look.py): they hold no
GuiDocument.xml, so FreeCAD opens them with every body hidden. Plain Python."""

import os
import shutil
import tempfile
import unittest
import zipfile

from fission180 import opened_look

FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures")


class SavedWithoutWindow(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="fission180-opened-look-")

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def _design(self, names):
        path = os.path.join(self.folder, "d%d.FCStd" % len(os.listdir(self.folder)))
        with zipfile.ZipFile(path, "w") as archive:
            for name in names:
                archive.writestr(name, "<x/>")
        return path

    def test_no_window_state(self):
        self.assertTrue(opened_look.saved_without_window(self._design(["Document.xml"])))

    def test_saved_with_a_window(self):
        path = self._design(["Document.xml", "GuiDocument.xml"])
        self.assertFalse(opened_look.saved_without_window(path))

    def test_not_a_design(self):
        plain = os.path.join(self.folder, "notes.txt")
        with open(plain, "w") as handle:
            handle.write("hello")
        self.assertFalse(opened_look.saved_without_window(plain))
        self.assertFalse(opened_look.saved_without_window(self._design(["other.xml"])))
        self.assertFalse(opened_look.saved_without_window(os.path.join(self.folder, "gone.FCStd")))
        self.assertFalse(opened_look.saved_without_window(""))

    def test_the_sciforge_designs_were_saved_without_one(self):
        for name in ("before_rename_box.FCStd", "before_rename_lip_and_groove.FCStd"):
            self.assertTrue(opened_look.saved_without_window(os.path.join(FIXTURES, name)), name)


if __name__ == "__main__":
    unittest.main()
