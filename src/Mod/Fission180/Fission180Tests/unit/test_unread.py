# SPDX-License-Identifier: LGPL-2.1-or-later
"""fission180/unread.py: what a design's file holds and this device cannot open."""

import os
import tempfile
import unittest
import zipfile

from fission180 import unread

XML = """<?xml version='1.0' encoding='utf-8'?>
<Document SchemaVersion="4"><Objects Count="3" Dependencies="1">
<ObjectDeps Name="Body" Count="0"/>
<Object type="PartDesign::Body" name="Body" id="1" />
<Object type="Fem::FemAnalysis" name="SimRun" id="2" ViewType="x"/>
<Object name="Odd" type="Path::FeaturePython" id="3"/>
</Objects><ObjectData Count="1"><Object name="Body"><Properties/></Object>
<Object type="Not::Counted" name="Inside"/></ObjectData></Document>"""


class TestUnread(unittest.TestCase):
    def test_reads_the_files_objects(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.FCStd")
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("Document.xml", XML)
            there = unread.in_file(path)
            self.assertEqual(there, {"Body": "PartDesign::Body", "SimRun": "Fem::FemAnalysis",
                                     "Odd": "Path::FeaturePython"})
            self.assertEqual(unread.missing(there, ["Body", "Odd"]), [("SimRun", "Fem::FemAnalysis")])
            self.assertEqual(unread.missing(there, there), [])
            with open(path, "wb") as handle:
                handle.write(b"no zip")
            self.assertEqual(unread.in_file(path), {})
        self.assertEqual(unread.in_file("/nowhere/at/all.FCStd"), {})

    def test_said_at_opening_and_once_at_the_save(self):
        left = [("SimRun", "Fem::FemAnalysis")]
        self.assertIn("solved results", unread.opened("D", left))
        self.assertIn("solve them again", unread.saved("D"))
        self.assertEqual(unread.saved("D"), "")
        unread.opened("E", left)
        unread.forget("E")
        self.assertEqual(unread.saved("E"), "")
        self.assertEqual(unread.opened("F", []), "")
        self.assertEqual(unread.saved("F"), "")

    def test_other_objects_are_named_by_kind(self):
        left = [("a", "Path::FeaturePython"), ("b", "Points::Feature")]
        for text in (unread.on_opening(left), unread.on_saving(left)):
            self.assertIn("2 objects", text)
            self.assertIn("FeaturePython", text)
            self.assertIn("Version History", text)


if __name__ == "__main__":
    unittest.main()
