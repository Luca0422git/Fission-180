# SPDX-License-Identifier: LGPL-2.1-or-later
"""A study solved for every configuration, in real FreeCAD with Gmsh and CalculiX, without a window:
Fission180Tests/headless/sim_configurations_check.py. Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from Fission180Tests.unit.test_configurations_freecad import _Check, _command  # noqa: E402


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SolvedConfigurations(_Check, unittest.TestCase):
    module, words, least = "sim_configurations_check", "sizes", 160


if __name__ == "__main__":
    unittest.main()
