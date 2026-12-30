# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling in real FreeCAD: Fission180Tests/headless/cooling_setup_check.py (a quick stand-in for
the solver) and cooling_check.py (the real one, on a small grid). Skipped when
FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import re
import unittest

from Fission180Tests.unit.test_sim_studies_freecad import _command, _run


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class Cooling(unittest.TestCase):
    def _check(self, module, word, least, **env):
        output = _run(module, **env)
        done = re.search(r"%s done (\d+)" % word, output)
        self.assertIsNotNone(done, output[-3000:])
        self.assertEqual(re.findall(r"\w+ BAD (.*)", output), [])
        self.assertGreaterEqual(int(done.group(1)), least, output[-2000:])

    def test_around_the_solver(self):
        self._check("cooling_setup_check", "setup", 31)

    def test_from_a_design_to_its_numbers(self):
        self._check("cooling_check", "cooling", 19, timeout=6600, COOLING_CELLS="12000")  # (GitHub: about 17 minutes,
        # Luca's server 41 beside the other slow ones: the limit is for one that hangs)


if __name__ == "__main__":
    unittest.main()
