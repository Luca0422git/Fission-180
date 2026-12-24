# SPDX-License-Identifier: LGPL-2.1-or-later
"""More of test_sim_studies_freecad.py: the second round, published benchmarks."""

import unittest

from Fission180Tests.unit import test_sim_studies_freecad as first


@unittest.skipUnless(first._command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SimStudies3(first.Runs, unittest.TestCase):
    def test_the_second_round(self):
        self._check("sim_second_check", "second", 14)

    def test_published_benchmarks(self):
        # (each on its finer mesh; by hand on both: the error against the mesh size)
        self._check("sim_published_check", "published", 31, PUBLISHED_MESHES="1")


if __name__ == "__main__":
    unittest.main()
