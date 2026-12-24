# SPDX-License-Identifier: LGPL-2.1-or-later
"""own_process.py in real FreeCAD: Fission180Tests/headless/own_process_check.py. Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD)."""

import re
import unittest

from Fission180Tests.unit.test_sim_studies_freecad import _command, _run


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class OwnProcess(unittest.TestCase):
    def test_a_solve_in_a_program_of_its_own(self):
        output = _run("own_process_check")
        self.assertRegex(output, r"own process done \d+ checks", output[-3000:])
        self.assertEqual(re.findall(r"own process BAD (.*)", output), [])


if __name__ == "__main__":
    unittest.main()
