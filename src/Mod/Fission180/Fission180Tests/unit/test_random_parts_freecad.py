# SPDX-License-Identifier: LGPL-2.1-or-later
"""The random parts that once came out wrong, and were put right, stay right: tools/fission180/night/fixed.jsonl,
each made in real FreeCAD (FISSION180_FC_CMD) and held against its calculated shape."""

import os
import re
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor

from Fission180Tests.unit.test_sim_studies_freecad import MODULE, _command

NIGHT = os.path.normpath(os.path.join(MODULE, "..", "..", "..", "tools", "fission180", "night"))
SHARES = 3  # programs beside one another: one after the other the parts take minutes


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
@unittest.skipUnless(os.path.isfile(os.path.join(NIGHT, "fixed.py")), "tools/fission180 is not here")
class RandomParts(unittest.TestCase):
    def test_each_is_still_right(self):
        with open(os.path.join(NIGHT, "fixed.jsonl"), encoding="utf-8") as file:
            parts = sum(1 for line in file if line.strip())
        code = (
            "import sys; sys.dont_write_bytecode = True; sys.path[:0] = [%r, %r]; import fixed; fixed.main()" % (NIGHT, MODULE)
        )
        runs = [
            subprocess.Popen(
                _command() + ["-c", code],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                env=dict(os.environ, FIXED_SHARE="%d/%d" % (share, SHARES)),
            )
            for share in range(1, SHARES + 1)
        ]
        with ThreadPoolExecutor(SHARES) as readers:
            told = [text.replace("\r", "\n") for text, _ in readers.map(lambda run: run.communicate(timeout=3600), runs)]
        played = 0
        for output in told:
            done = re.search(r"^fixed done (\d+)", output, re.M)
            self.assertIsNotNone(done, output[-3000:])
            self.assertEqual(re.findall(r"^fixed BAD (.*)", output, re.M), [])
            played += int(done.group(1))
        self.assertEqual(played, parts)

    def test_a_slow_computer_makes_the_same_part(self):
        """The repair of a cut is limited by how much it tries, not by seconds: this one took longer than the 15 that it had
        once, on a busy computer, and came out wrong."""
        code = "import sys; sys.dont_write_bytecode = True; sys.path[:0] = [%r, %r]; import fixed; fixed.main()" % (NIGHT, MODULE)
        run = subprocess.run(
            _command() + ["-c", code],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=1800,
            env=dict(os.environ, FIXED_ONLY="A tunnel through crossing holes", FIXED_CLOCK="2"),
        )
        output = run.stdout.replace("\r", "\n")
        self.assertRegex(output, r"(?m)^fixed done [1-9]", output[-3000:])
        self.assertEqual(re.findall(r"^fixed BAD (.*)", output, re.M), [])


if __name__ == "__main__":
    unittest.main()
