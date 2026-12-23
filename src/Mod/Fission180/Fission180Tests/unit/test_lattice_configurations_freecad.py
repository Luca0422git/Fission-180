# SPDX-License-Identifier: LGPL-2.1-or-later
"""A lattice's numbers as columns of the Configuration Table, in real FreeCAD without a window:
Fission180Tests/headless/lattice_configurations_check.py. Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from Fission180Tests.unit.test_configurations_freecad import _Check, _command  # noqa: E402


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class LatticeConfigurations(_Check, unittest.TestCase):
    module, words, least = "lattice_configurations_check", "lattice sizes", 340

    def test_the_mill_found_nothing(self):
        self.assertNotIn("configurations matrix BAD", self.output)


if __name__ == "__main__":
    unittest.main()
