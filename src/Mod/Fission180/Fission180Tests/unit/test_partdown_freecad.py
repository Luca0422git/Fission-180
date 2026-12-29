# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Partdown importer's hands in real FreeCAD, without a window: runs the checks
Fission180Tests/headless/partdown_*_check.py. Skipped when FreeCAD is not found (run_tests.sh gives its
command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = {  # module: how many checks it makes at least
    "partdown_splines_check": 21,
    "partdown_ways_check": 45,
    "partdown_build_check": 120,
    "partdown_features_check": 50,
    "partdown_holes_check": 35,
    "partdown_shaping_check": 21,
    "partdown_copies_check": 41,
    "partdown_faces_check": 41,
    "partdown_joints_check": 111,
    "partdown_rounds_check": 29,
    "partdown_wrap_check": 16,
    "partdown_thin_check": 40,
    "partdown_update_check": 60,
    "partdown_shapes_check": 63,
    "partdown_strokes_check": 16,
    "partdown_gears_check": 10,
    "partdown_text_check": 22,
    "partdown_drawings_check": 39,
    "partdown_rims_check": 32,
    "partdown_follow_check": 80,
    "partdown_keeps_check": 36,
    "partdown_three_check": 32,
    "partdown_again_check": 60,
    "partdown_parts_check": 75,
    "partdown_finished_check": 28,
    "partdown_step_check": 82,
    "partdown_step_parts_check": 45,
}


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class PartdownInFreeCAD(unittest.TestCase):
    def test_checks(self):
        for module, least in CHECKS.items():
            with self.subTest(module):
                code = (
                    "import sys; sys.path.insert(0, %r); "
                    "from Fission180Tests.headless import %s as c; c.main()" % (MODULE, module)
                )
                run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=900)
                out = (run.stdout + run.stderr).replace("\r", "\n")
                done = re.search(r"partdown [\w ]+ done (\d+)", out)
                self.assertIsNotNone(done, out[-2000:])
                self.assertEqual(re.findall(r"partdown BAD (.*)", out), [], out[-3000:])
                self.assertGreaterEqual(int(done.group(1)), least)


if __name__ == "__main__":
    unittest.main()
