# SPDX-License-Identifier: LGPL-2.1-or-later
"""MESH parity round of 2026-12-22 in real FreeCAD: runs Fission180Tests/headless/
mesh_parity_check.py in FreeCAD processes of their own. Skipped when FreeCAD is not found
(run_tests.sh gives its command in FISSION180_FC_CMD)."""
import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = {"groups": 12, "read": 3}


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class MeshParity(unittest.TestCase):
    def _case(self, name):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import mesh_parity_check as c; c.main([%r])"
            % (MODULE, name)
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        done = re.search(r"mesh parity done (\d+)", output)
        self.assertIsNotNone(done, "FreeCAD stopped (exit %s)\n%s" % (run.returncode, output[-2000:]))
        self.assertEqual(int(done.group(1)), CHECKS[name], output[-2000:])
        self.assertEqual(re.findall(r"mesh parity BAD (.*)", output), [])


def _add(name):
    setattr(MeshParity, "test_" + name, lambda self: self._case(name))


for _name in CHECKS:
    _add(_name)


if __name__ == "__main__":
    unittest.main()
