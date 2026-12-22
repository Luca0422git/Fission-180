# SPDX-License-Identifier: LGPL-2.1-or-later
"""The geometry behind the parity round's MODIFY work (arrow snap, Full Round, threads...), checked
by Fission180Tests/headless/modify_parity_check.py in a FreeCAD process of its own. Skipped when
FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
LIMIT = 600


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ModifyParity(unittest.TestCase):
    def test_every_check_passed(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import modify_parity_check as c; c.main()" % MODULE
        )
        done = subprocess.run(
            _command() + ["-c", code],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            timeout=LIMIT,
        )
        out = done.stdout.decode("utf-8", "replace").replace("\r", "\n")
        bad = re.findall(r"modify parity BAD (.*)", out)
        last = re.search(r"modify parity done (\d+)", out)
        self.assertEqual(bad, [], out[-3000:])
        self.assertIsNotNone(last, out[-3000:])
        self.assertGreaterEqual(int(last.group(1)), 158, out[-3000:])


if __name__ == "__main__":
    unittest.main()
