# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's changes in FreeCAD's compiled part (core patches #29 to #79): runs
Fission180Tests/headless/core_patches_check.py in a FreeCAD process of its own under a time limit
(without them two cases froze FreeCAD or ended it), and kernel_crash_check.py (#61) and
wrong_arguments_check.py (#72 to #76) in others. On the plain FreeCAD 1.1.4, which has none of them,
the tests are skipped and say so. Skipped too when FreeCAD is not found (run_tests.sh gives its
command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import signal
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
LIMIT = 300
CHECKS = (258, 275)  # in a program without #53, and with it


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


def _run(check, **more):
    """What Fission180Tests/headless/<check>.py prints in a FreeCAD of its own."""
    code = (
        "import sys; sys.path.insert(0, %r); "
        "from Fission180Tests.headless import %s as c; c.main()" % (MODULE, check)
    )
    run = subprocess.Popen(
        _command() + ["-c", code],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        start_new_session=True,  # (the time limit ends the program the script starts too)
        env=dict(os.environ, **more),
    )
    try:
        out, _ = run.communicate(timeout=LIMIT)
    except subprocess.TimeoutExpired:
        os.killpg(run.pid, signal.SIGKILL)
        out, _ = run.communicate()
    return out.decode("utf-8", "replace").replace("\r", "\n")


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class CorePatches(unittest.TestCase):
    def test_core_patches(self):
        output = _run("core_patches_check")
        done = re.search(r"core patches done (\d+)", output)
        self.assertIsNotNone(done, "frozen or ended: " + output[-2000:])
        if "stock program" in output:
            self.skipTest("skipped: stock program")
        self.assertEqual(re.findall(r"core patches BAD (.*)", output), [])
        self.assertIn(int(done.group(1)), CHECKS, output[-2000:])

    def test_watchers_that_are_not_told_of_what_is_read(self):
        output = _run("quiet_while_reading_check")
        done = re.search(r"quiet check done (\d+)", output)
        self.assertIsNotNone(done, output[-2000:])
        self.assertEqual(re.findall(r"quiet check BAD (.*)", output), [])
        self.assertGreaterEqual(int(done.group(1)), 105, output[-2000:])

    def test_a_crash_inside_the_kernel_is_a_failed_step(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "crash.log")
            output = _run("kernel_crash_check", FISSION180_CRASH_FILE=path)
            self.assertIn("kernel crash done", output, "the program ended: " + output[-2000:])
            if "kernel crash SKIP" in output:
                self.skipTest("skipped: a program without #61")
            self.assertEqual(re.findall(r"kernel crash BAD (.*)", output), [])
            self.assertIn("kernel crash done 24", output, output[-2000:])
            parts = output.split("kernel crash start ")[1:]
            silent = [part[:60] for part in parts if "geometry kernel crashed" not in part]
            self.assertEqual((len(parts), silent), (14, []))  # (each of them does crash)
            with open(path) as crash_log:  # (a crash that is not the kernel's is told as before)
                self.assertIn("Segmentation fault", crash_log.read(), output[-2000:])

    def test_a_slip_in_a_script_never_ends_the_program(self):
        output = _run("wrong_arguments_check")
        self.assertRegex(output, r"wrong arguments done \d+", "the program ended: " + output[-2000:])
        if "wrong arguments SKIP" in output:
            self.skipTest("skipped: a program without #72 to #76")
        self.assertEqual(re.findall(r"wrong arguments BAD (.*)", output), [])
        starts, ends = (len(re.findall("wrong arguments %s " % one, output)) for one in ("start", "OK"))
        self.assertEqual(starts, ends, output[-2000:])
        self.assertIn("wrong arguments OK and the program still computes", output, output[-2000:])


if __name__ == "__main__":
    unittest.main()
