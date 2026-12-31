# SPDX-License-Identifier: LGPL-2.1-or-later
"""The random parts that once came out wrong, and were put right, stay right: tools/fission180/night/fixed.jsonl,
each made in real FreeCAD (FISSION180_FC_CMD) and held against its calculated shape."""

import os
import re
import subprocess
import unittest

from Fission180Tests.unit.test_sim_studies_freecad import MODULE, _command

NIGHT = os.path.normpath(os.path.join(MODULE, "..", "..", "..", "tools", "fission180", "night"))


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
@unittest.skipUnless(os.path.isfile(os.path.join(NIGHT, "fixed.py")), "tools/fission180 is not here")
class RandomParts(unittest.TestCase):
    def test_each_is_still_right(self):
        with open(os.path.join(NIGHT, "fixed.jsonl"), encoding="utf-8") as file:
            parts = sum(1 for line in file if line.strip())
        code = (
            "import sys; sys.dont_write_bytecode = True; sys.path[:0] = [%r, %r]; import fixed; fixed.main()" % (NIGHT, MODULE)
        )
        run = subprocess.run(
            _command() + ["-c", code], capture_output=True, text=True, timeout=3600, errors="replace"
        )
        output = (run.stdout + run.stderr).replace("\r", "\n")
        done = re.search(r"^fixed done (\d+)", output, re.M)
        self.assertIsNotNone(done, output[-3000:])
        self.assertEqual(re.findall(r"^fixed BAD (.*)", output, re.M), [])
        self.assertEqual(int(done.group(1)), parts, output[-2000:])


if __name__ == "__main__":
    unittest.main()
