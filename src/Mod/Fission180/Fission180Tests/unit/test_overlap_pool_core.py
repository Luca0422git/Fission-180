# SPDX-License-Identifier: LGPL-2.1-or-later
"""How long the programs of an interference check may take for a pair (fission180/overlap_pool.py): their own work
counts, not what else the computer does meanwhile. No FreeCAD."""

import os
import subprocess
import sys
import unittest
from unittest import mock

from fission180 import overlap_pool


class Spent(unittest.TestCase):
    def _program(self):
        program = object.__new__(overlap_pool._Program)
        program.process = None
        return program

    def test_only_its_own_work_counts(self):
        program, clock, work = self._program(), [100.0], [7.0]
        with mock.patch.object(overlap_pool, "_worked", lambda _process: work[0]), mock.patch.object(
            overlap_pool.time, "monotonic", lambda: clock[0]
        ):
            program.begin()
            clock[0], work[0] = 140.0, 10.0
            self.assertEqual(program.spent(), max(3.0, 40.0 / overlap_pool.PATIENT))
            work[0] = 45.0
            self.assertEqual(program.spent(), 38.0)

    def test_the_clock_where_the_computer_does_not_say(self):
        program, clock = self._program(), [100.0]
        with mock.patch.object(overlap_pool, "_worked", lambda _process: None), mock.patch.object(
            overlap_pool.time, "monotonic", lambda: clock[0]
        ):
            program.begin()
            clock[0] = 140.0
            self.assertEqual(program.spent(), 40.0)

    @unittest.skipUnless(os.path.exists("/proc/self/stat") or os.name == "nt", "nobody says it here")
    def test_what_a_program_worked(self):
        code = "import time\nwhile time.process_time() < 0.5: pass\nprint('done', flush=True)\ninput()"
        with subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as busy:
            busy.stdout.readline()
            worked = overlap_pool._worked(busy)
            busy.communicate(b"\n")
        self.assertGreater(worked, 0.4)
        self.assertLess(worked, 5.0)


if __name__ == "__main__":
    unittest.main()
