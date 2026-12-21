# SPDX-License-Identifier: LGPL-2.1-or-later
"""MESH workspace bugs of the 2026-12-21 hunt (broken files, inside-out bodies, bodies of several
parts, Smooth of a coarse box), in real FreeCAD: runs Fission180Tests/headless/mesh_hunt2_check.py
in FreeCAD processes of their own. Skipped when FreeCAD is not found (run_tests.sh gives its
command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = {"read": 8, "files": 3, "repair": 14, "cut": 5, "smooth": 8, "remesh": 7, "convert": 18, "groups": 3,
          "pieces": 8, "components": 7, "scale": 6, "once": 7, "scan": 1, "empty": 2}


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class MeshHunt2(unittest.TestCase):
    def _case(self, name):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import mesh_hunt2_check as c; c.main([%r])"
            % (MODULE, name)
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=600)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        done = re.search(r"mesh hunt done (\d+)", output)
        self.assertIsNotNone(done, "FreeCAD stopped (exit %s)\n%s" % (run.returncode, output[-2000:]))
        self.assertEqual(int(done.group(1)), CHECKS[name], output[-2000:])
        self.assertEqual(re.findall(r"mesh hunt BAD (.*)", output), [])


def _add(name):
    setattr(MeshHunt2, "test_" + name, lambda self: self._case(name))


for _name in CHECKS:
    _add(_name)


if __name__ == "__main__":
    unittest.main()
