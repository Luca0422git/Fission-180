# SPDX-License-Identifier: LGPL-2.1-or-later
"""A window from right to left: the order of numbers and names in a sentence, style sheets, icons (no Qt)."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import i18n, i18n_bidi as bidi, mirror  # noqa: E402

A, L, F, P, R = "طول", bidi.LRI, bidi.FSI, bidi.PDI, bidi.RLM


class _Language:
    def __init__(self, code):
        self.code = code

    def __enter__(self):
        self.before = i18n.language()
        i18n.use(self.code)

    def __exit__(self, *_):
        i18n.use(self.before)


class TestOrder(unittest.TestCase):
    def test_numbers_keys_and_paths_in_a_sentence(self):
        for inside in ("20 mm", "10 x 20 x 5 mm", "-5", "Ctrl+Z", "Ctrl + Shift + S", "3D", "100n", ".step", "45°", "12.5 %",
                       "/home/part.step", "7.8 g/cm³"):
            got = bidi.ordered("%s %s %s" % (A, inside, A))
            self.assertEqual(got, "%s %s%s%s %s" % (A, L, inside, P, A), inside)

    def test_twice_is_once(self):
        for text in (A + " 20 mm", "Bracket", "20 mm", "<b>Body</b> 5 mm", "<p>%s 5 mm</p><p>Body 1</p>" % A, "- 3", "▸ More", "\n"):
            for side in (False, True):
                once = bidi.ordered(text, side)
                self.assertEqual(bidi.ordered(once, side), once, text)
                self.assertEqual(bidi.plain(once), text.replace("▸", "◂"))

    def test_names_alone(self):
        self.assertEqual(bidi.ordered("Body1"), "Body1")
        self.assertEqual(bidi.ordered("Body1", True), R + L + "Body1" + P)
        self.assertEqual(bidi.ordered("Extrude (2)"), L + "Extrude (2)" + P)
        self.assertEqual(bidi.ordered("..."), "...")

    def test_filled(self):
        self.assertEqual(bidi.filled("{a}: {b}", {"a": A, "b": "Body 1"}), "%s%s%s: %sBody 1%s" % (F, A, P, F, P))
        self.assertEqual(bidi.filled("{a}", {"a": "Body 1"}), "Body 1")
        self.assertEqual(bidi.filled("{n} " + A, {"n": "3"}), "3 " + A)
        self.assertEqual(bidi.filled("{n} " + A, {"n": "-3"}), "%s-3%s %s" % (F, P, A))
        self.assertEqual(bidi.filled("Pick {a}", {"a": "Body 1"}), "Pick Body 1")  # (not translated)
        self.assertIn('color="#fff"', bidi.filled('<font color="{c}">{a}</font>', {"c": "#fff", "a": "x"}))
        self.assertEqual(bidi.filled("%s (*.step);;{all}" % A, {"all": "x"}), A + " (*.step);;x")


class TestLanguage(unittest.TestCase):
    def test_the_signs_are_only_on_the_screen(self):
        with _Language("xr"):
            text = i18n.tr("{name}: {size}", name="Body1", size="20 mm")
            self.assertEqual(str.__str__(text), "Body1: 20 mm")
            self.assertTrue(bidi.SIGNS.search(i18n.shown(text)))
            self.assertIn("20 mm", i18n.shown(text))

    def test_other_languages_have_none(self):
        for code in ("en", "xx"):
            with _Language(code):
                text = i18n.shown(i18n.tr("{name}: {size}", name="Body1", size="20 mm"))
                self.assertFalse(bidi.SIGNS.search(text))
                self.assertEqual(mirror.across(100, 10, 20), 10)
                self.assertEqual(mirror.in_order(1, 2), (1, 2))
                self.assertEqual(mirror.picture("qa_undo", "/x/qa_undo.svg"), "/x/qa_undo.svg")

    def test_places(self):
        with _Language("xr"):
            self.assertEqual(mirror.across(100, 10, 20), 70)
            self.assertEqual(mirror.in_order(1, 2), (2, 1))


class TestPictures(unittest.TestCase):
    def test_sheet(self):
        for given, wanted in (
            ("a { padding-left: 4px; }", "a { padding-right: 4px; }"),
            ("a { border-right: 1px solid #333; }", "a { border-left: 1px solid #333; }"),
            ("a { border-top-left-radius: 2px; }", "a { border-top-right-radius: 2px; }"),
            ("a { padding: 4px 26px 4px 8px; }", "a { padding: 4px 8px 4px 26px; }"),
            ("a { border-width: 0px 0px 0px 4px; border-style: solid; }", "a { border-width: 0px 4px 0px 0px; border-style: solid; }"),
            ("a { text-align: left; }", "a { text-align: left; }"),
            ("a { padding: 4px 8px; }", "a { padding: 4px 8px; }"),
            ("a { padding: 1px 2px 3px }", "a { padding: 1px 2px 3px }"),
            ("a::left-arrow { left: 4px; }", "a::left-arrow { left: 4px; }"),
        ):
            self.assertEqual(mirror.sheet(given), wanted)
            self.assertEqual(mirror.sheet(wanted), given)

    def test_icons_with_a_direction(self):
        folder = os.path.join(os.path.dirname(mirror.__file__), "icons", "ui")
        for name in mirror.TURNED:
            with open(os.path.join(folder, name + ".svg"), encoding="utf-8") as stream:
                text = stream.read()
            turned = mirror.turned_svg(text)
            self.assertIn("scale(-1 1)", turned, name)
            self.assertEqual(len(re.findall("<g", turned)), len(re.findall("<g", text)) + 1)


if __name__ == "__main__":
    unittest.main()
