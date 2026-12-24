# SPDX-License-Identifier: LGPL-2.1-or-later
"""The guides say of a simulation study that is not switched on that it is still grey in the list, and no
longer say so once it is."""

import os
import unittest

from fission180 import simulation_core as core

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", "..", "docs", "fission180"))
GUIDES = ("nonlinear.md", "cheat-sheet.md", "known-issues.md")


@unittest.skipUnless(os.path.isdir(DOCS), "the guides are not beside the module")
class Guides(unittest.TestCase):
    def test_they_say_which_study_is_still_grey(self):
        for key in ("quasi_static", "event"):
            words = "till grey in the list: %s." % core.study_type_title(key)
            for name in GUIDES:
                with open(os.path.join(DOCS, name), encoding="utf-8") as handle:
                    said = words in handle.read()
                self.assertEqual(said, not core.study_type_available(key), "%s: %s" % (name, key))


if __name__ == "__main__":
    unittest.main()
