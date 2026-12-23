# SPDX-License-Identifier: LGPL-2.1-or-later
"""Hover texts with words from a design are never read as a page (fission180/plain_tip.py)."""

import unittest

from fission180.plain_tip import plain


class PlainTip(unittest.TestCase):
    def test_ordinary_words_stay_as_they_are(self):
        self.assertEqual(plain("Fillet 1\nError: too large"), "Fillet 1\nError: too large")

    def test_a_tag_is_shown_letter_by_letter(self):
        shown = plain('<img src="//other/x.png">\nCode 1')
        self.assertNotIn("<img", shown)
        self.assertIn("&lt;img src=", shown)
        self.assertIn("<br>Code 1", shown)

    def test_an_entity_is_not_made_a_tag(self):
        self.assertIn("&amp;lt;b&amp;gt;", plain("&lt;b&gt;"))


if __name__ == "__main__":
    unittest.main()
