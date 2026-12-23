# SPDX-License-Identifier: LGPL-2.1-or-later
"""Runs headless/body_gap_check.py in real FreeCAD (FISSION180_FC_CMD)."""

import re
import unittest

from Fission180Tests.unit.test_sim_studies_freecad import _command, _run


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class BodyGap(unittest.TestCase):
    def test_same_contacts_with_less_measuring(self):
        output = _run("body_gap_check")
        done = re.search(r"gaps done (\d+)", output)
        self.assertIsNotNone(done, output[-3000:])
        self.assertEqual(re.findall(r"gaps BAD (.*)", output), [])
        self.assertGreaterEqual(int(done.group(1)), 7, output[-2000:])


if __name__ == "__main__":
    unittest.main()
