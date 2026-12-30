# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fillets and chamfers that count as valid and are wrong are mended or refused, and one that does not fit leaves the part
it was tried on as it was: runs Fission180Tests/headless/blend_harm_check.py in real FreeCAD without a window. Skipped
when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

MODULE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class BlendHarm(unittest.TestCase):
    def test_every_check_passes(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import blend_harm_check as c; c.main()" % MODULE
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        self.assertEqual(re.findall(r"blend harm BAD (.*)", output), [], output[-3000:])
        done = re.search(r"blend harm done (\d+)", output)
        self.assertIsNotNone(done, output[-2000:])
        self.assertGreaterEqual(int(done.group(1)), 49)


if __name__ == "__main__":
    unittest.main()
