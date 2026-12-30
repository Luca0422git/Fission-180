# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which design files were saved without a window (fission180/opened_look.py): they hold no
GuiDocument.xml, so FreeCAD opens them with every body hidden. Plain Python."""

import os
import shutil
import tempfile
import unittest
import zipfile
from unittest import mock

from fission180 import opened_look

FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures")


class SavedWithoutWindow(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="fission180-opened-look-")

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def _design(self, names, text="<x/>"):
        path = os.path.join(self.folder, "d%d.FCStd" % len(os.listdir(self.folder)))
        with zipfile.ZipFile(path, "w") as archive:
            for name in names:
                archive.writestr(name, text)
        return path

    def test_no_window_state(self):
        self.assertTrue(opened_look.saved_without_window(self._design(["Document.xml"])))

    def test_saved_with_a_window(self):
        path = self._design(["Document.xml", "GuiDocument.xml"])
        self.assertFalse(opened_look.saved_without_window(path))

    def test_a_design_saved_with_a_window_is_not_unpacked(self):
        # (Python's zipfile made an object of each of the thousands of files in a big one, at each opening)
        path = self._design(["Document.xml", "GuiDocument.xml"] + ["Shape%d.brp" % i for i in range(20)])
        with mock.patch.object(zipfile, "ZipFile", side_effect=AssertionError("unpacked")):
            self.assertFalse(opened_look.saved_without_window(path))
        with open(path, "rb") as file:
            whole = file.read()
        cut = os.path.join(self.folder, "cut.FCStd")
        with open(cut, "wb") as file:
            file.write(whole[:-30])
        self.assertEqual(opened_look._directory(cut), b"")
        self.assertFalse(opened_look.saved_without_window(cut))
        with zipfile.ZipFile(path, "a") as archive:
            archive.comment = b"with some words after it"
        self.assertIn(b"GuiDocument.xml", opened_look._directory(path))

    def test_not_a_design(self):
        plain = os.path.join(self.folder, "notes.txt")
        with open(plain, "w") as handle:
            handle.write("hello")
        self.assertFalse(opened_look.saved_without_window(plain))
        self.assertFalse(opened_look.saved_without_window(self._design(["other.xml"])))
        self.assertFalse(opened_look.saved_without_window(os.path.join(self.folder, "gone.FCStd")))
        self.assertFalse(opened_look.saved_without_window(""))

    def test_what_was_hidden_on_purpose(self):
        thing = '<Object name="%s"><Properties><Property name="Label"><String value="Bool"/></Property>%s</Properties></Object>'
        eye = '<Property name="Visibility" type="App::PropertyBool"><Bool value="%s"/></Property>'
        text = '<Document><Objects><Object type="PartDesign::Body" name="Body"/></Objects><ObjectData>%s</ObjectData></Document>' % (
            thing % ("Body", eye % "true") + thing % ("Tool", eye % "false") + thing % ("Old", ""))
        path = self._design(["Document.xml"], text)
        self.assertEqual(opened_look.hidden_in(path), {"Tool"})
        self.assertEqual(opened_look.hidden_in(self._design(["Document.xml"], text[:-30])), {"Tool"})  # (cut off: no error)
        self.assertEqual(opened_look.hidden_in(os.path.join(self.folder, "gone.FCStd")), set())

    def test_the_sciforge_designs_were_saved_without_one(self):
        for name in ("before_rename_box.FCStd", "before_rename_lip_and_groove.FCStd"):
            self.assertTrue(opened_look.saved_without_window(os.path.join(FIXTURES, name)), name)


if __name__ == "__main__":
    unittest.main()
