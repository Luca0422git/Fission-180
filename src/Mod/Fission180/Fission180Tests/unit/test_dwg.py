# SPDX-License-Identifier: LGPL-2.1-or-later
"""DWG through a free converter (dwg.py), with stand-in programs that take the real ones' command
lines. Runs without FreeCAD."""

import os
import shutil
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import dwg  # noqa: E402

LIBRE = """#!/bin/sh
[ "$1" = "-y" ] && [ "$2" = "-o" ] || exit 2
cat "$4" > "$3"
"""
ODA = """#!/bin/sh
# folder in, folder out, version, type, recurse, audit, which files
[ $# -eq 7 ] && [ "$3" = ACAD2000 ] && [ "$5" = 0 ] || exit 2
end=$(echo "$4" | tr A-Z a-z)
cat "$1/$7" > "$2/${7%.*}.$end"
"""
NOTHING = "#!/bin/sh\necho 'cannot read it'\nexit 1\n"


@unittest.skipIf(os.name == "nt", "the stand-ins are shell scripts")
class DwgTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fission180-dwg-test-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.usual, self.set = dwg._usual_places, dwg._set_program
        self.addCleanup(self.restore)
        dwg._usual_places = lambda: [os.path.join(self.dir, "ODA", "*", "ODAFileConverter")]
        self.chosen = ""
        dwg._set_program = lambda: self.chosen
        dwg._READ.clear()

    def restore(self):
        dwg._usual_places, dwg._set_program = self.usual, self.set

    def program(self, name, text):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as handle:
            handle.write(text)
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        return path

    def file(self, name, text="drawing"):
        path = os.path.join(self.dir, name)
        with open(path, "w") as handle:
            handle.write(text)
        return path

    def test_none_installed_says_what_is_needed(self):
        self.assertIsNone(dwg.converter("dxf"))
        with self.assertRaisesRegex(dwg.DwgError, "free program"):
            dwg.as_dxf(self.file("a.dwg"))

    def test_the_newest_installed_one_is_found(self):
        self.program("ODA/ODAFileConverter 25.4/ODAFileConverter", ODA)
        newest = self.program("ODA/ODAFileConverter 26.7/ODAFileConverter", ODA)
        self.assertEqual(dwg.converter("dwg"), ("oda", newest))

    def test_each_program_both_ways(self):
        for name, text in (("ODA/1/ODAFileConverter", ODA), ("lib/dwg2dxf", LIBRE)):
            self.chosen = self.program(name, text)
            if "lib" in name:
                self.program("lib/dxf2dwg", LIBRE)
            source = self.file("Pièce à plat.dwg", "drawing " + name)
            made = dwg.as_dxf(source)
            self.assertTrue(made.endswith(".dxf"))
            with open(made) as handle:
                self.assertEqual(handle.read(), "drawing " + name)
            self.assertEqual(dwg.as_dxf(source), made)  # (not converted twice)
            target = os.path.join(self.dir, "Sortie é.dwg")
            dwg.write(self.file("b.dxf", "back"), target)
            with open(target) as handle:
                self.assertEqual(handle.read(), "back")

    def test_libredwgs_other_half_missing(self):
        self.chosen = self.program("lib/dwg2dxf", LIBRE)
        self.assertEqual(dwg.converter("dxf")[1], self.chosen)
        self.assertIsNone(dwg.converter("dwg"))

    def test_one_that_fails_keeps_the_old_file(self):
        self.chosen = self.program("lib/dxf2dwg", NOTHING)
        target = self.file("old.dwg", "old")
        with self.assertRaisesRegex(dwg.DwgError, "dxf2dwg did not write a DWG from b.dxf"):
            dwg.write(self.file("b.dxf"), target)
        with open(target) as handle:
            self.assertEqual(handle.read(), "old")
        self.assertEqual(sorted(os.listdir(self.dir)), ["b.dxf", "lib", "old.dwg"])

    def test_another_file_is_left_as_it_is(self):
        path = self.file("a.dxf")
        self.assertEqual(dwg.as_dxf(path), path)

    def test_kinds(self):
        for path, kind in (
            ("C:\\Program Files\\ODA\\ODAFileConverter 26.7.0\\ODAFileConverter.exe", "oda"),
            ("/opt/dxf2dwg", "libredwg"),
            ("C:/Program Files/QCAD/dwg2dwg.bat", "qcad"),
            ("/usr/bin/gimp", None),
            ("", None),
        ):
            self.assertEqual(dwg.kind_of(path), kind, path)


if __name__ == "__main__":
    unittest.main()
