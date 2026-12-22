# SPDX-License-Identifier: LGPL-2.1-or-later
"""Would a program written by MANUFACTURE break a tool or the part without a word? Runs a part of
Fission180Tests/headless/cam_safety_hunt.py in real FreeCAD without a window: every sixth
operation and every whole program, their posted text judged by an independent checker
(cam_safety_lib). Skipped when FreeCAD is not found (run_tests.sh gives its command in
FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class CamSafety(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import cam_safety_hunt as c; c.main()" % MODULE
        )
        run = subprocess.run(
            _command() + ["-c", code],
            capture_output=True,
            text=True,
            timeout=900,
            env=dict(os.environ, FISSION180_CAM_PART="1/6"),
        )
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"cam safety done (\d+)", self.output)
        self.assertIsNotNone(done, self.output[-2000:])
        ran = re.findall(r"cam safety (?:safe|refused|warned|alarm|SILENT|ERROR) ", self.output)
        self.assertEqual(int(done.group(1)), len(ran))
        self.assertGreater(len(ran), 45)

    def test_no_fault_is_silent(self):
        self.assertEqual(re.findall(r"cam safety (?:SILENT|ERROR) (.*)", self.output), [])


class Checker(unittest.TestCase):
    """The checker itself: faults planted by hand in a program, and a safe one."""

    HEAD = "G21 G90\nT1 M6\nS1000 M3\nG0 Z5\nG0 X-10 Y15\n"
    FLAT = {"type": "flat", "diameter": 6, "number": 1, "flute_length": 18}

    def kinds(self, program, **tool):
        from Fission180Tests.headless import cam_safety_lib as lib

        def part(x, y, z):
            return (x > 0) & (x < 40) & (y > 0) & (y < 30) & (z > -12) & (z < -1)

        block = lib.Block([-2, -2, -12, 42, 32, 0], part)
        return {f.kind for f in lib.check(program, [dict(self.FLAT, **tool)], block)}

    def test_a_safe_program(self):
        self.assertEqual(self.kinds(self.HEAD + "G1 Z-1 F100\nG1 X50\nG0 Z5\nM30"), set())
        inch = "G20 G90\nT1 M6 S900 M3\nG0 Z0.2\nG0 X-.4 Y0.6\nG1 Z-.04 F4\nG1 X2\n"
        self.assertEqual(self.kinds(inch), set())

    def test_planted_faults(self):
        cut = self.HEAD + "G1 Z-%s F100\nG1 X50\n"
        self.assertEqual(self.kinds(cut % 3), {"part"})
        self.assertEqual(self.kinds(self.HEAD + "G0 Z-1\nG0 X20"), {"rapid"})
        self.assertEqual(self.kinds(self.HEAD + "G0 X20\nG1 Z-1 F100", type="face"), {"plunge"})
        self.assertIn("spindle", self.kinds((cut % 1).replace("S1000 M3", "")))
        self.assertIn("hand", self.kinds((cut % 1) + "G0 Z5\nM0\n"))
        self.assertNotIn("hand", self.kinds((cut % 1) + "G0 Z5\nM5\nM0\n"))
        self.assertIn("units", self.kinds((cut % 1).replace("G21 ", "")))


if __name__ == "__main__":
    unittest.main()
