# SPDX-License-Identifier: LGPL-2.1-or-later
"""The last step of a design suppressed, or behind the history marker: the bodies are those of the
design without it. Runs Fission180Tests/headless/last_step_off_check.py without a window over the golden
models whose last step makes or changes bodies. Skipped when FreeCAD is not found (run_tests.sh gives
its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
MODELS = "bodies_,mirror_body,pattern_b,pattern_circ,comp_pattern,direct_sil,surface4_,book_thread"


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class LastStepOff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import last_step_off_check as c; c.main()" % MODULE
        )
        run = subprocess.run(
            _command() + ["-c", code],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=600,
            env=dict(os.environ, FISSION180_LAST_MODELS=MODELS),
        )
        cls.output = run.stdout.replace("\r", "\n")

    def test_every_model_ran(self):
        done = re.findall(r"last step done (\d+)", self.output)
        self.assertTrue(done and int(done[0]) >= 45, self.output[-3000:])

    def test_the_bodies_are_those_without_it(self):
        self.assertEqual(re.findall(r"last step (?:BAD|ERROR) (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
