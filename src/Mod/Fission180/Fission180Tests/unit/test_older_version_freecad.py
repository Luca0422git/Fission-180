# SPDX-License-Identifier: LGPL-2.1-or-later
"""Designs with new things that 0.1.0-beta.5.0 opened and saved (Fission180Tests/headless/
older_version_check.py), and that every kind of step made in Python since then can be brought back
(fission180/adopt.py). The first needs FreeCAD (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import subprocess
import unittest

from Fission180Tests.unit.test_configurations_freecad import _Check, _command
from fission180 import adopt

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "fission180")


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class OlderVersion(_Check, unittest.TestCase):
    module, words, least = "older_version_check", "older version", 40


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class Ends(unittest.TestCase):
    def test_a_program_that_opened_a_design_ends_well(self):
        path = os.path.join(os.path.dirname(HERE), "fixtures", "saved_by_beta5_code.FCStd")
        code = "import FreeCAD as App; App.closeDocument(App.openDocument(%r).Name); print('all done')" % path
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=300)
        self.assertIn("all done", run.stdout)
        self.assertEqual(run.returncode, 0, (run.stdout + run.stderr)[-1500:])


class Known(unittest.TestCase):
    def test_the_classes_are_where_adopt_looks(self):
        for module, name, _words in adopt.KINDS.values():
            with open(os.path.join(PACKAGE, module + ".py"), encoding="utf-8") as handle:
                self.assertRegex(handle.read(), r"(?m)^class %s\b" % re.escape(name))


if __name__ == "__main__":
    unittest.main()
