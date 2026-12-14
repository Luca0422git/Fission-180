# SPDX-License-Identifier: LGPL-2.1-or-later
"""docs_core.words() works each written word out once and shares the result (efficiency sweep
S02-10: the AI documentation index held 191,275 copies of 11,114 words, about 6.6 MB more).
It must give the same words as before for every document of the library, and equal words
must be one string. Plain Python, no FreeCAD."""

import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)

from fission180.ai import docs_core  # noqa: E402

DOCS = os.path.join(ROOT, "docs", "ai")


def old_words(text):
    """words() as it was before the memo."""
    out = []
    for word in docs_core._WORD.findall(text.lower()):
        if word in docs_core.STOP:
            continue
        out.append(docs_core.stem(word) if "_" not in word else word)
        if "_" in word:
            out.extend(docs_core.stem(p) for p in word.split("_") if p and p not in docs_core.STOP)
    return out


class MemoisedWords(unittest.TestCase):
    def test_same_words_for_every_document(self):
        checked = 0
        for folder, _dirs, files in os.walk(DOCS):
            for name in sorted(files):
                if os.path.splitext(name)[1].lower() not in docs_core.DOC_TYPES:
                    continue
                with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                    text = f.read()
                self.assertEqual(docs_core.words(text), old_words(text), name)
                self.assertEqual(docs_core.words(text), old_words(text), name)  # from the memo
                checked += 1
        self.assertGreater(checked, 50)

    def test_odd_words(self):
        for text in (
            "",
            "The AND of",
            "fillet_sets __x__ a_b_c holes_",
            "Sketches RUNNING ies",
            "x" * 5 + " 1234 12_34 ünïcode café_au_lait",
        ):
            self.assertEqual(docs_core.words(text), old_words(text), text)

    def test_one_string_per_word(self):
        a = docs_core.words("holes in plates")
        b = docs_core.words("the hole of a plate")
        self.assertIs(a[0], b[0])  # "hole"
        self.assertIs(a[1], b[1])  # "plate"

    def test_results_can_be_changed(self):
        a = docs_core.words("fillet edges")
        a.append("extra")
        self.assertEqual(docs_core.words("fillet edges"), ["fillet", "edge"])

    def test_memo_is_bounded(self):
        saved = dict(docs_core._MEMO), docs_core.MEMO_MAX
        try:
            docs_core._MEMO.clear()
            docs_core.MEMO_MAX = 3
            self.assertEqual(
                docs_core.words("one two three four five"), old_words("one two three four five")
            )
            self.assertEqual(len(docs_core._MEMO), 3)
        finally:
            docs_core._MEMO.clear()
            docs_core._MEMO.update(saved[0])
            docs_core.MEMO_MAX = saved[1]


if __name__ == "__main__":
    unittest.main()
