# SPDX-License-Identifier: LGPL-2.1-or-later
"""A person's own programs in their folder, and OpenSCAD files as text (code_programs.py, code_scad.py); what the translated
programs make is checked in real FreeCAD (Fission180Tests/headless/code_scad_check.py)."""

import os
import random
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import code_lang, code_programs, code_scad  # noqa: E402
from Fission180Tests.fixtures.scad_cases import CASES  # noqa: E402

TEXT = "make(box(1, 2, 3))\n"


class Own(unittest.TestCase):
    def setUp(self):
        self.place = tempfile.TemporaryDirectory()
        code_programs.FOLDER[0] = os.path.join(self.place.name, "programs")

    def tearDown(self):
        code_programs.FOLDER[0] = None
        self.place.cleanup()

    def test_saved_listed_loaded_deleted(self):
        self.assertEqual(code_programs.names(), [])
        code_programs.save("  Dübel   8 mm ", TEXT[:-1])
        code_programs.save("a plate", "x = 1\n")
        self.assertEqual(code_programs.names(), ["a plate", "Dübel 8 mm"])
        self.assertEqual(code_programs.load("Dübel 8 mm"), TEXT)
        self.assertEqual(code_programs.save("A Plate", "x = 2\n"), "a plate")  # (one file on Windows)
        self.assertEqual(code_programs.load("a plate"), "x = 2\n")
        code_programs.remove("a plate")
        self.assertEqual(code_programs.names(), ["Dübel 8 mm"])
        self.assertEqual(len(os.listdir(code_programs.folder())), 1)

    def test_names_that_do_not_go(self):
        for name in ("", "  ", "a/b", "..", "../x", "a:b", "CON", "x" * 61, "a\\b", ".hidden"):
            with self.assertRaises(code_programs.ProgramError, msg=name):
                code_programs.save(name, TEXT)
        for name in ("../x", "nothing"):
            with self.assertRaises(code_programs.ProgramError):
                code_programs.load(name)
        with self.assertRaises(code_programs.ProgramError):
            code_programs.save("empty", "  \n")

    def test_what_is_no_file(self):
        """A device or a pipe never ends; half an emoji cannot be written. Said, and nothing half stays behind."""
        for path in (self.place.name, os.devnull if os.name != "nt" else self.place.name):
            with self.assertRaises(code_programs.ProgramError):
                code_programs.read(path)
        path = os.path.join(self.place.name, "one.txt")
        code_programs.write(path, TEXT)
        with self.assertRaises(code_programs.ProgramError):
            code_programs.write(path, "x = '\ud83d'\n")
        self.assertEqual((code_programs.read(path)[0], os.listdir(self.place.name)), (TEXT, ["one.txt"]))

    def test_files(self):
        path = os.path.join(self.place.name, "one.txt")
        code_programs.write(path, TEXT)
        self.assertEqual(code_programs.read(path), (TEXT, None))
        for raw, said in ((b"\xef\xbb\xbfmake(box(1, 2, 3))\r\n", TEXT), ("a = 'ü'".encode("cp1252"), "a = 'ü'\n")):
            with open(path, "wb") as handle:
                handle.write(raw)
            self.assertEqual(code_programs.read(path)[0], said)
        for raw in (b"PK\x03\x04\0\0\xff", b"", b"x = 1\n" * 20000):
            with open(path, "wb") as handle:
                handle.write(raw)
            with self.assertRaises(code_programs.ProgramError):
                code_programs.read(path)
        with self.assertRaises(code_programs.ProgramError):
            code_programs.read(os.path.join(self.place.name, "nowhere.txt"))


class Scad(unittest.TestCase):
    def test_what_is_missing_is_said(self):
        found = code_scad.translate("include <lib.scad>\nhull() { cube(1); sphere(2); }\ncube(3);\nminkowski() cube(1);\n"
                                    "b = a * 2;\na = 3;\ntranslate([b, 0, 0]) cube(1);\nuse <x.scad>\nwheel(3);")
        self.assertEqual([line for line, _what in found.missing], [1, 2, 4, 5, 7, 8, 9])
        self.assertEqual(found.program.count("# not read"), 5)
        self.assertIn("box(3, 3, 3)", found.program)

    def test_a_cut_without_its_first_shape_is_not_made(self):
        with self.assertRaises(code_scad.ScadError):
            code_scad.translate("difference() { hull() cube(1); cube(3); }")
        with self.assertRaises(code_scad.ScadError):
            code_scad.translate("intersection() { hull() cube(1); cube(3); }")

    def test_what_cannot_be_read_at_all(self):
        for text, line in (("cube([1, 2, 3)", 1), ("a = 3;\ncube(3", 2), ("cube(1);\n}", 2), ("cube(3)", 1), ("a = ;", 1),
                           ("cube(1) §;", 1), ("module a( { }", 1)):
            with self.assertRaises(code_scad.ScadError, msg=text) as caught:
                code_scad.translate(text)
            self.assertEqual(caught.exception.line, line, text)
        for text in ("", "// nothing", "a = 3;", "(" * 5000, "cube(" + "[" * 5000, "{" * 5000, "cube(1);" * 40000,
                     "a=" + "-" * 9000 + "1;cube(a);"):
            with self.assertRaises(code_scad.ScadError, msg=text[:20]):
                code_scad.translate(text)

    def test_a_strangers_file(self):
        """Made to be slow (1,500 modules in a row took minutes, a list of 60,000 10 s): read or refused in time."""
        row = "".join("module m%d() { m%d(); }\n" % (i, i + 1) for i in range(1500)) + "module m1500() cube(1);\nm0();"
        ring = "".join("module m%d() { m%d(); }\n" % (i, (i + 1) % 900) for i in range(900)) + "m0();"
        for what, text in (("a row", row), ("a ring", ring), ("a list", "a = [" + "1," * 60000 + "1]; cube(1);"),
                           ("one in another", "".join("module a%d() {" % i for i in range(50)) + "}" * 50 + "cube(1);")):
            started = time.monotonic()
            try:
                code_scad.translate(text)
            except code_scad.ScadError:
                pass
            self.assertLess(time.monotonic() - started, code_scad.SECONDS + 5, what)

    def test_too_long_is_ended(self):
        before = code_scad.SECONDS
        code_scad.SECONDS = 0.0
        try:
            with self.assertRaisesRegex(code_scad.ScadError, "too involved"):
                code_scad.translate("cube(1);")
        finally:
            code_scad.SECONDS = before
        self.assertIn("box(1, 1, 1)", code_scad.translate("cube(1);").program)

    def test_modules_that_come_back_to_themselves(self):
        calls = {"a": {"b"}, "b": {"c"}, "c": {"a", "d"}, "d": {"e"}, "e": set(), "f": {"f", "e"}, "g": {"a", "gone"}}
        self.assertEqual(code_scad._in_circles(calls), {"a", "b", "c", "f"})

    def test_nothing_read_says_why(self):
        with self.assertRaisesRegex(code_scad.ScadError, "line 2: hull"):
            code_scad.translate("a = 1;\nhull() cube(a);")

    def test_broken_files(self):
        """Files with a piece cut out or doubled: read, or refused in words; never anything else, and never for long."""
        dice = random.Random(7)
        started = time.monotonic()
        for _ in range(1500):
            text = dice.choice(CASES)[1]
            a, b = sorted(dice.randrange(len(text) + 1) for _ in range(2))
            text = dice.choice([text[:a] + text[b:], text[:b] + text[a:], text[:a] + dice.choice("()[]{};,=*\"'$?:") + text[a:]])
            try:
                code_lang.parse(code_scad.translate(text).program)
            except code_scad.ScadError:
                pass
        self.assertLess(time.monotonic() - started, 60)


if __name__ == "__main__":
    unittest.main()
