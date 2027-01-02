# SPDX-License-Identifier: LGPL-2.1-or-later
"""A result's sentences are kept in English and read in the window's language again (fission180/saved_words.py)."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from fission180 import i18n, saved_words  # noqa: E402

TEXTS = """
msgid "The air stands still."
msgstr "Die Luft steht."

msgid "{opening} is small for the grid."
msgstr "{opening} ist klein für das Gitter."

msgid "Choose Fine."
msgstr "Fein wählen."

msgid "Not made: {reason}"
msgstr "Nicht gemacht: {reason}"

msgid "{n} face lost its fillet."
msgid_plural "{n} faces lost their fillet."
msgstr[0] "{n} Fläche verlor ihre Rundung."
msgstr[1] "{n} Flächen verloren ihre Rundung."
"""


class SavedWords(unittest.TestCase):
    def setUp(self):
        with tempfile.NamedTemporaryFile("w", suffix=".po", delete=False, encoding="utf-8") as stream:
            stream.write(TEXTS)
        self.addCleanup(os.remove, stream.name)
        patch = mock.patch.object(i18n, "files", lambda code: [stream.name])
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(i18n.use, "en")
        i18n.use("de")

    def _reads(self, english, wanted):
        found = saved_words.known_words(english)
        self.assertEqual(found, english)  # (it is still the English)
        self.assertEqual(i18n.shown(found), wanted)

    def test_one_sentence(self):
        self._reads("The air stands still.", "Die Luft steht.")
        self._reads("Rear vent is small for the grid.", "Rear vent ist klein für das Gitter.")

    def test_several_sentences_and_one_nobody_knows(self):
        self._reads("Vent 1 is small for the grid. Choose Fine.", "Vent 1 ist klein für das Gitter. Fein wählen.")
        self._reads("Something else. Choose Fine.", "Something else. Fein wählen.")
        self._reads("Something else.", "Something else.")

    def test_a_sentence_in_a_place(self):
        self._reads("Not made: The air stands still.", "Nicht gemacht: Die Luft steht.")
        self._reads("Not made: Gmsh said no.", "Nicht gemacht: Gmsh said no.")

    def test_one_and_many(self):
        self._reads("1 face lost its fillet.", "1 Fläche verlor ihre Rundung.")
        self._reads("3 faces lost their fillet.", "3 Flächen verloren ihre Rundung.")

    def test_known_text_knows_counted_texts(self):
        for english, wanted in (("1 face lost its fillet.", "1 Fläche verlor ihre Rundung."), ("3 faces lost their fillet.", "3 Flächen verloren ihre Rundung.")):
            self.assertEqual(i18n.shown(i18n.known_text(english)), wanted)
        self.assertIs(type(i18n.known_text("My faces lost their fillet.")), str)  # (no number: somebody's name)

    def test_english_is_left_alone(self):
        i18n.use("en")
        self.assertIs(type(saved_words.known_words("Choose Fine.")), str)


if __name__ == "__main__":
    unittest.main()
