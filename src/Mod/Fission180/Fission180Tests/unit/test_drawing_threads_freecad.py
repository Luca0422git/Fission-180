# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawings of modeled threads: the same lines, and seldom worked out: Fission180Tests/headless/drawing_threads_check.py;
and of springs, hoses and bent rods whose surface is one long face: Fission180Tests/headless/long_faces_check.py. Each is
run in a FreeCAD process of its own. Skipped when FreeCAD is not found (run_tests.sh gives its command
in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
LIMIT = 900


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class DrawingThreads(unittest.TestCase):
    def _all_pass(self, check, word, least):
        code = "import sys; sys.path.insert(0, %r); from Fission180Tests.headless import %s as c; c.main()" % (MODULE, check)
        done = subprocess.run(
            _command() + ["-c", code],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            timeout=LIMIT,
        )
        out = done.stdout.decode("utf-8", "replace").replace("\r", "\n")
        bad = re.findall(word + r" BAD (.*)", out)
        last = re.search(word + r" done (\d+) checks, (\d+) bad", out)
        self.assertEqual(bad, [], out[-3000:])
        self.assertIsNotNone(last, out[-3000:])
        self.assertGreaterEqual(int(last.group(1)), least, out[-3000:])

    def test_threads(self):
        self._all_pass("drawing_threads_check", "threads", 37)

    def test_long_faces(self):
        self._all_pass("long_faces_check", "long", 27)


if __name__ == "__main__":
    unittest.main()
