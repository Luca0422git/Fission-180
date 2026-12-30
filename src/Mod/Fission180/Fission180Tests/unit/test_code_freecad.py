# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Code step in real FreeCAD: runs the checks of Fission180Tests/headless/code_*check.py without a window.
Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import concurrent.futures
import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
ALONE = True  # a line of a program has 60 seconds, and three FreeCADs run here: beside three other files that was too little
# (the module, which of its checks, how many there are at least): each in a FreeCAD of its own, three at a time
CHECKS = (
    ("code_check", "parts", 160), ("code_check", "examples", 75), ("code_check", "bolts", 15), ("code_check", "files,ordinary", 60),
    ("code_check", "programs,silent", 60), ("code_check", "answers,orphan,inside,once,changed,odd", 60),
    ("code_check", "letters", 20), ("code_check", "later,gone,rim", 30),
    ("code_check", "life,operations,copies,running", 40), ("code_design_check", "", 105),
    ("code_parts_check", "threads", 45), ("code_parts_check", "facts,refusals", 40), ("code_parts_check", "holes,gears,snaps", 85),
    ("code_scad_check", "", 140),
)


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


def _run(name, only):
    code = (
        "import sys; sys.path.insert(0, %r); "
        "from Fission180Tests.headless import %s as c; c.main(%r)" % (MODULE, name, only)
    )
    env = dict(os.environ, LANG="C.UTF-8", LC_ALL="C.UTF-8")  # (texts)
    run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=1800, env=env)
    return (run.stdout + run.stderr).replace("\r", "\n")


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class CodeInFreeCAD(unittest.TestCase):
    def test_checks(self):
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            outputs = list(pool.map(lambda one: _run(*one[:2]), CHECKS))
        for (name, only, least), output in zip(CHECKS, outputs):
            with self.subTest("%s %s" % (name, only)):
                self.assertEqual(re.findall(r"code BAD (.*)", output), [])
                done = re.search(r"code done (\d+)", output)
                self.assertIsNotNone(done, output[-2000:])
                self.assertGreaterEqual(int(done.group(1)), least, output[-2000:])


if __name__ == "__main__":
    unittest.main()
