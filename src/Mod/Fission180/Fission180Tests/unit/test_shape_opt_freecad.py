# SPDX-License-Identifier: LGPL-2.1-or-later
"""The engine of Shape Optimization where NumPy and SciPy surely are: in FreeCAD's own Python (FISSION180_FC_CMD, set by
run_tests.sh). Runs test_shape_opt_core.py and the quick form of headless/shape_opt_benchmarks.py there."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


def _run(code):
    code = "import sys; sys.path.insert(0, %r); " % MODULE + code
    run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=1800)
    return (run.stdout + run.stderr).replace("\r", "\n")


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ShapeOptimizationEngine(unittest.TestCase):
    def test_the_core_tests(self):
        output = _run(
            "import unittest; from Fission180Tests.unit import test_shape_opt_core as t; "
            "r = unittest.TextTestRunner(stream=sys.stdout).run(unittest.defaultTestLoader.loadTestsFromModule(t)); "
            "print('engine tests', r.testsRun, 'bad', len(r.failures) + len(r.errors), 'skipped', len(r.skipped))"
        )
        found = re.search(r"engine tests (\d+) bad (\d+) skipped (\d+)", output)
        self.assertIsNotNone(found, output[-3000:])
        self.assertGreater(int(found.group(1)), 15)
        self.assertEqual((found.group(2), found.group(3)), ("0", "0"), output[-4000:])

    def test_the_quick_benchmarks(self):
        output = _run("from Fission180Tests.headless import shape_opt_benchmarks as b; b.main([])")
        self.assertRegex(output, r"shape opt benchmarks done \d+, bad 0", output[-3000:])


if __name__ == "__main__":
    unittest.main()
