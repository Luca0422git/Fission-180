# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission's symbol fonts for Android (fission180/android_fonts_core.py): every character Fission
shows has a glyph in the fonts the APK brings, the scan that finds those characters, the fonts'
own character lists, the licences, and Qt's Android fallback lists. Runs without FreeCAD and Qt.

When test_every_character_fission_shows_has_a_glyph fails: a string in Fission has a character no
font of android_fonts_core.FALLBACK has, so Android would draw it as a box. Use a character one of
them has, or add a font with an allowed licence (its licence file next to it, an entry in FALLBACK).
"""

import os
import sys
import tempfile
import unittest

MODULE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, MODULE)

from fission180 import android_fonts_core as core  # noqa: E402

PACKAGE = os.path.join(MODULE, "fission180")


class FontsCoverWhatFissionShows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.found = core.ui_characters(MODULE)
        cls.fonts = {family: core.code_points(path) for path, family in core.font_paths(PACKAGE)}

    def test_every_character_fission_shows_has_a_glyph(self):
        missing = core.missing(self.found, self.fonts)
        self.assertEqual(missing, [], "no glyph in Fission's fonts (Android draws a box):\n" + "\n".join(
            "  %s  in %s" % (core.describe(c), ", ".join(self.found[c][:4])) for c in missing))

    def test_the_reported_ones_are_found_and_covered(self):
        # Luca's photos (2026-12-15): the backspace key everywhere, the ribbon's drop-down marks
        for char, where in (("⌫", "fission180/vr_keyboard_core.py"), ("⌫", "fission180/vr_keypad_core.py"),
                            ("▾", "fission180/ribbon_ui.py")):
            self.assertIn(where, self.found.get(char, []), core.describe(char))
            self.assertTrue(any(ord(char) in points for points in self.fonts.values()), core.describe(char))

    def test_the_fonts_are_readable_and_large(self):
        for family, points in self.fonts.items():
            self.assertGreater(len(points), 500, family)
        self.assertIn(ord("A"), self.fonts["DejaVu Sans"])
        self.assertIn(0x232B, self.fonts["DejaVu Sans"])  # (erase to the left)
        self.assertNotIn(0x2316, self.fonts["DejaVu Sans"])  # (position indicator: Symbols 2 has it)
        self.assertIn(0x2316, self.fonts["Noto Sans Symbols 2"])
        self.assertIn(0x27C2, self.fonts["Noto Sans Math"])

    def test_each_font_has_its_licence_file(self):
        for name, _family, licence in core.FALLBACK:
            self.assertTrue(os.path.isfile(os.path.join(PACKAGE, core.FONTS_FOLDER, name)), name)
            path = os.path.join(PACKAGE, core.FONTS_FOLDER, licence)
            self.assertTrue(os.path.isfile(path), licence)
            with open(path, "r", encoding="utf-8") as handle:
                text = handle.read()
            self.assertTrue("SIL Open Font License" in text or "Bitstream Vera" in text, licence)

    def test_the_build_installs_them(self):
        # (CMake installs fission180/fonts/*.ttf and *.txt; the APK carries Mod/Fission180 from that install)
        with open(os.path.join(MODULE, "CMakeLists.txt"), "r", encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("fission180/fonts/*.ttf fission180/fonts/*.txt", text)
        for name, _family, licence in core.FALLBACK:
            self.assertTrue(name.endswith(".ttf") and licence.endswith(".txt"), (name, licence))


class Scan(unittest.TestCase):
    def test_strings_escapes_and_chr_not_docstrings_or_comments(self):
        source = ('"""Module ★ docstring."""\n'
                  "# a comment ☆\n"
                  "def f():\n"
                  '    """Docstring ☐."""\n'
                  '    return "Delete ⌫", "\\u25be", chr(0x2691), chr(65), b"x"\n'
                  "LABEL = f'{1} ✓'\n")
        self.assertEqual(core.python_characters(source), set("⌫▾⚑✓"))

    def test_not_drawn_characters_are_left_out(self):
        self.assertFalse(core.drawn("﻿"))  # (a byte-order mark)
        self.assertFalse(core.drawn("a"))
        self.assertTrue(core.drawn(" "))  # (a no-break space is drawn: a space glyph)
        self.assertTrue(core.drawn("⌫"))

    def test_folders_tests_and_data_files(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "fission180"))
            os.makedirs(os.path.join(root, "Fission180Tests"))
            with open(os.path.join(root, "fission180", "a.py"), "w", encoding="utf-8") as handle:
                handle.write('X = "→"\n')
            with open(os.path.join(root, "fission180", "b.json"), "w", encoding="utf-8") as handle:
                handle.write('{"k": "↑"}')
            with open(os.path.join(root, "fission180", "c.md"), "w", encoding="utf-8") as handle:
                handle.write("↓")
            with open(os.path.join(root, "Fission180Tests", "t.py"), "w", encoding="utf-8") as handle:
                handle.write('Y = "←"\n')
            found = core.ui_characters(root)
        self.assertEqual(found, {"→": ["fission180/a.py"], "↑": ["fission180/b.json"]})

    def test_missing(self):
        self.assertEqual(core.missing("→↑", {"a": {0x2192}}), ["↑"])
        self.assertEqual(core.missing("→", {"a": set(), "b": {0x2192}}), [])

    def test_the_letters_of_a_language_are_the_devices(self):
        self.assertEqual(core.missing("हिन्दी 简体中文 日本語 한국어。「」（）→"[:-1], {}), [" "])
        self.assertEqual(core.missing("⌫Жع", {}), ["Ж", "ع", "⌫"])  # (a symbol, Cyrillic, Arabic: Fission's fonts)


class CodePoints(unittest.TestCase):
    def test_not_a_font(self):
        with tempfile.NamedTemporaryFile(suffix=".ttf", delete=False) as handle:
            handle.write(b"not a font at all")
            path = handle.name
        try:
            with self.assertRaises(ValueError):
                core.code_points(path)
        finally:
            os.unlink(path)

    def test_a_cut_font(self):
        path = core.font_paths(PACKAGE)[1][0]
        with open(path, "rb") as handle:
            data = handle.read()
        with tempfile.NamedTemporaryFile(suffix=".ttf", delete=False) as handle:
            handle.write(data[:200])
            cut = handle.name
        try:
            with self.assertRaises(ValueError):
                core.code_points(cut)
        finally:
            os.unlink(cut)


class AndroidFallbackLists(unittest.TestCase):
    OURS = ["DejaVu Sans", "Noto Sans Symbols"]

    def test_after_the_interface_font(self):
        self.assertEqual(core.with_fallbacks("Roboto;Droid Sans;Droid Sans Fallback", self.OURS),
                         "Roboto;DejaVu Sans;Noto Sans Symbols;Droid Sans;Droid Sans Fallback")

    def test_twice_changes_nothing(self):
        once = core.with_fallbacks("Roboto;Droid Sans", self.OURS)
        self.assertEqual(core.with_fallbacks(once, self.OURS), once)

    def test_empty_and_one(self):
        self.assertEqual(core.with_fallbacks("", self.OURS), "DejaVu Sans;Noto Sans Symbols")
        self.assertEqual(core.with_fallbacks("Droid Serif", self.OURS), "Droid Serif;DejaVu Sans;Noto Sans Symbols")

    def test_the_three_lists_from_the_loaders_values(self):
        got = dict(core.fallback_environment({}, self.OURS))
        self.assertEqual(sorted(got), ["QT_ANDROID_FONTS", "QT_ANDROID_FONTS_MONOSPACE", "QT_ANDROID_FONTS_SERIF"])
        self.assertTrue(got["QT_ANDROID_FONTS"].startswith("Roboto;DejaVu Sans;"))
        self.assertTrue(got["QT_ANDROID_FONTS_MONOSPACE"].startswith("Droid Sans Mono;DejaVu Sans;"))
        set_here = dict(core.fallback_environment({"QT_ANDROID_FONTS": "Inter;Roboto"}, self.OURS))
        self.assertEqual(set_here["QT_ANDROID_FONTS"], "Inter;DejaVu Sans;Noto Sans Symbols;Roboto")

    def test_dejavu_first(self):
        self.assertEqual(core.families()[0], "DejaVu Sans")
        self.assertEqual(len(core.families()), len(set(core.families())))


if __name__ == "__main__":
    unittest.main()
