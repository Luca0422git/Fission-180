# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI's sketch tools used wrongly and at length, in real FreeCAD without a window: runs
Fission180Tests/headless/ai_sketch_hunt_check.py, its cases side by side (two of them used to end
the program: a case that dies fails here by itself). Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
GROUPS = (  # which cases one FreeCAD runs, about the same time each
    ("formulas", "long", "bringing_in"),
    ("constraints",),
    ("splits",),
    ("dimensions", "drawing", "changing"),
)


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


def _run(names):
    code = (
        "import sys; sys.path.insert(0, %r); "
        "from Fission180Tests.headless import ai_sketch_hunt_check as c; c.main(%r)"
        % (MODULE, names)
    )
    run = subprocess.run(
        _command() + ["-c", code],
        capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace",
        env=dict(os.environ, PYTHONIOENCODING="utf-8"),
    )
    return (run.stdout + run.stderr).replace("\r", "\n")


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class AiSketchHunt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ThreadPoolExecutor(len(GROUPS)) as pool:
            cls.outputs = dict(zip(GROUPS, pool.map(_run, GROUPS)))

    def test_every_case_ran(self):
        for names, output in self.outputs.items():
            with self.subTest(cases=names):
                self.assertRegex(output, r"ai sketch check done \d+", output[-2000:])

    def test_every_check_passed(self):
        for names, output in self.outputs.items():
            with self.subTest(cases=names):
                self.assertEqual(re.findall(r"ai sketch check BAD (.*)", output), [])


if __name__ == "__main__":
    unittest.main()
