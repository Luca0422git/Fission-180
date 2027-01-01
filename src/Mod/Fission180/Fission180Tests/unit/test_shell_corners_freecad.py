# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shells of parts whose curved sides end at flat faces (a half-round block, a post with a flat),
outside walls of tapered parts, and the search for the thickest wall, in real FreeCAD:
Fission180Tests/headless/shell_corners_check.py (the bug hunt of 2026-12-21).
Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
LIMIT = 900
CASES = {"case_flats": 21, "case_tapered": 22, "case_points": 8, "case_shapes": 10, "case_crashes": 9, "case_step": 5, "case_surfaces": 12, "case_search": 5, "case_busy_plate": 4}  # case: the least number of its checks


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


def _run(case):
    code = (
        "import sys; sys.path.insert(0, %r); "
        "from Fission180Tests.headless import shell_corners_check as c; c.main(%r)" % (MODULE, case)
    )
    done = subprocess.run(
        _command() + ["-c", code],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        timeout=LIMIT,
    )
    return done.stdout.decode("utf-8", "replace").replace("\r", "\n")


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ShellCorners(unittest.TestCase):
    def test_every_check_passed(self):
        # (each case in a FreeCAD of its own, two at a time)
        with ThreadPoolExecutor(2) as pool:
            outputs = dict(zip(CASES, pool.map(_run, CASES)))
        for case, least in CASES.items():
            with self.subTest(case=case):
                out = outputs[case]
                self.assertEqual(re.findall(r"shell corners BAD (.*)", out), [], out[-3000:])
                last = re.search(r"shell corners done (\d+)", out)
                self.assertIsNotNone(last, out[-3000:])
                self.assertGreaterEqual(int(last.group(1)), least, out[-3000:])


if __name__ == "__main__":
    unittest.main()
