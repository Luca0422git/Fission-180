# SPDX-License-Identifier: LGPL-2.1-or-later
"""Paste New, and every other way a component or a design is copied, makes one that shares nothing with the
first, in real FreeCAD without a window: runs Fission180Tests/headless/paste_new_check.py,
copied_names_check.py and copies_once_check.py and expects every check to pass. Skipped when FreeCAD
is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class PasteNewChecks(unittest.TestCase):
    def test_paste_new(self):
        self._passes("paste_new_check", "paste new", 300)

    def test_the_names_in_every_kind_of_copy(self):
        self._passes("copied_names_check", "copied names", 122)

    def test_a_copy_of_many_bodies_is_looked_at_once(self):
        self._passes("copies_once_check", "copies once", 13)

    def _passes(self, module, word, least):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import %s as c; c.main()" % (MODULE, module)
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        done = re.search(word + r" done (\d+)", output)
        self.assertIsNotNone(done, output[-3000:])
        self.assertGreaterEqual(int(done.group(1)), least, output[-3000:])
        self.assertNotIn(word + " BAD", output)
