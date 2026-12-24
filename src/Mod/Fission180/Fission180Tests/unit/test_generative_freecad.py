# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generative Design in real FreeCAD (fission180/generative.py), without a window:
Fission180Tests/headless/generative_check.py. Skipped when FreeCAD is not found (run_tests.sh gives its command in
FISSION180_FC_CMD)."""

import unittest

from Fission180Tests.unit.test_configurations_freecad import _Check, _command


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class Generative(_Check, unittest.TestCase):
    module, words, least = "generative_check", "generative", 130


if __name__ == "__main__":
    unittest.main()
