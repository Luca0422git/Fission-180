# SPDX-License-Identifier: LGPL-2.1-or-later
"""Three bodies with contacts of different types, solved in real FreeCAD with Gmsh and CalculiX, without a
window: Fission180Tests/headless/sim_contacts_check.py. Skipped when FreeCAD is not found (run_tests.sh
gives its command in FISSION180_FC_CMD)."""

import os
import re
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from Fission180Tests.unit.test_configurations_freecad import MODULE, _command  # noqa: E402


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ThreeBodies(unittest.TestCase):
    def test_each_contact_acts_between_its_own_two_bodies(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import sim_contacts_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=1200)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        self.assertEqual([], re.findall(r"contacts check BAD (.*)", output), output[-3000:])
        done = re.search(r"contacts check done (\d+)", output)
        self.assertIsNotNone(done, output[-3000:])
        self.assertGreaterEqual(int(done.group(1)), 27, output[-2000:])


if __name__ == "__main__":
    unittest.main()
