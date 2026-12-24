# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is remembered under a shape's address keeps that shape, in real FreeCAD:
Fission180Tests/headless/shape_caches_check.py. Skipped when FreeCAD is not found (run_tests.sh gives its command in
FISSION180_FC_CMD)."""

import unittest

from Fission180Tests.unit.test_sim_studies_freecad import Runs, _command


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ShapeCaches(Runs, unittest.TestCase):
    def test_the_shape_is_kept_with_what_is_remembered_of_it(self):
        self._check("shape_caches_check", "shape caches", 17)


if __name__ == "__main__":
    unittest.main()
