# SPDX-License-Identifier: LGPL-2.1-or-later
"""Runs headless/overlap_check_check.py in real FreeCAD (FISSION180_FC_CMD)."""

import unittest

from Fission180Tests.unit.test_sim_studies_freecad import Runs, _command


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class Overlaps(Runs, unittest.TestCase):
    def test_the_same_overlaps_with_less_work(self):
        self._check("overlap_check_check", "overlaps", 6)


if __name__ == "__main__":
    unittest.main()
