# SPDX-License-Identifier: LGPL-2.1-or-later
"""own_process.py with Python itself as the other program (in real FreeCAD: headless/own_process_check.py)."""

import glob
import os
import subprocess
import sys
import tempfile
import time
import unittest

try:
    import numpy as np
except ImportError:
    np = None

from fission180 import crashlog_core, own_process
from fission180.simulation_core import SimulationError
from Fission180Tests.unit import own_process_jobs as jobs

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _until(true, seconds=20.0):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        time.sleep(0.02)
    return true()


@unittest.skipIf(np is None, "numpy")
class TestOwnProcess(unittest.TestCase):
    def setUp(self):
        self.before = own_process.COMMAND[0], own_process.START_S[0], tempfile.tempdir
        own_process.COMMAND[0] = sys.executable
        self.folder = tempfile.TemporaryDirectory()
        tempfile.tempdir = self.folder.name
        self.state = dict(own_process.STATE)

    def tearDown(self):
        own_process.COMMAND[0], own_process.START_S[0], tempfile.tempdir = self.before
        self.folder.cleanup()

    def _left(self):
        return glob.glob(os.path.join(self.folder.name, "fission180_own_*"))

    def _count(self, name):
        return own_process.STATE[name] - self.state[name]

    def test_the_same_numbers_to_the_last_digit(self):
        there, here = own_process.run(jobs.sums, 999, scale=1.1), jobs.sums(999, scale=1.1)
        self.assertNotEqual(there["pid"], os.getpid())
        self.assertEqual(there["x"].tobytes(), here["x"].tobytes())
        self.assertEqual(there["sum"], here["sum"])
        self.assertEqual((self._count("runs"), self._count("here"), self._left()), (1, 0, []))

    def test_numpy_takes_one_thread_there_unless_the_person_says_another_number(self):
        given = os.environ.pop("OPENBLAS_NUM_THREADS", None)
        try:
            self.assertEqual(own_process.run(jobs.threads), "1")
            os.environ["OPENBLAS_NUM_THREADS"] = "3"
            self.assertEqual(own_process.run(jobs.threads), "3")
        finally:
            os.environ.pop("OPENBLAS_NUM_THREADS")
            if given is not None:
                os.environ["OPENBLAS_NUM_THREADS"] = given

    @unittest.skipUnless(os.path.isdir("/proc/self/fd"), "Linux")
    def test_its_own_file_is_closed_while_it_works(self):
        self.assertEqual([f for f in own_process.run(jobs.open_files) if "in.pkl" in f], [])  # (Windows deletes no open file)

    def test_it_says_how_far_it_is(self):
        said = []
        self.assertEqual(own_process.run(jobs.slow, 0.6, progress=lambda *a: said.append(a)), "done")
        told = [a for a in said if a[:2] == (0.5, "Half way")]
        self.assertTrue(told)
        arrays = [a[2] for a in told if a[2] is not None]
        self.assertEqual(len(arrays), 1)  # (once a second)
        self.assertEqual(list(arrays[0]), [0.0, 1.0, 2.0, 3.0])

    def test_cancel_ends_it_at_once(self):
        where = os.path.join(self.folder.name, "pid")

        class Mine(Exception):
            pass

        with self.assertRaises(Mine):
            own_process.run(jobs.silent, where, progress=lambda *a: not os.path.exists(where), stopped=Mine)
        self.assertEqual((self._count("cancelled"), self._left(), own_process._RUNNING), (1, [], {}))
        with open(where) as handle:
            self.assertFalse(crashlog_core.pid_alive(int(handle.read() or 0)))

    def test_what_it_raises_comes_through(self):
        with self.assertRaises(jobs.Told) as caught:
            own_process.run(jobs.fail, "told")
        self.assertEqual(str(caught.exception), "Give the chip a power.")
        with self.assertRaises(MemoryError):
            own_process.run(jobs.fail, "memory")
        with self.assertRaises(RuntimeError) as caught:
            own_process.run(jobs.fail, "odd")
        self.assertEqual(str(caught.exception), "Odd: this and that")
        self.assertEqual(self._left(), [])

    def test_a_program_that_dies_is_a_sentence(self):
        with self.assertRaises(SimulationError) as caught:
            own_process.run(jobs.fail, "crash")
        self.assertEqual(str(caught.exception), own_process.DIED)
        self.assertEqual((self._count("crashed"), self._count("here"), self._left()), (1, 0, []))

    def test_no_other_program_it_runs_here(self):
        for command in (False, os.path.join(self.folder.name, "nothing"), "/bin/true"):
            if command == "/bin/true" and not os.path.exists(command):
                continue
            own_process.COMMAND[0] = command
            self.assertEqual(own_process.run(jobs.sums, 9)["pid"], os.getpid(), command)
        self.assertEqual(self._left(), [])

    def test_a_function_or_a_value_that_cannot_be_sent_runs_here(self):
        self.assertEqual(own_process.run(lambda progress=None: os.getpid()), os.getpid())
        self.assertEqual(own_process.run(jobs.sums, 9, scale=_Unsendable(2.0))["pid"], os.getpid())
        self.assertEqual(self._left(), [])

    def test_it_ends_when_this_program_is_killed(self):
        where = os.path.join(self.folder.name, "pid")
        code = "import sys; sys.path.insert(0, %r); from Fission180Tests.unit import own_process_jobs as j; j.start_silent(%r)"
        parent = subprocess.Popen([sys.executable, "-c", code % (ROOT, where)], env=dict(os.environ, TMPDIR=self.folder.name,
                                                                                        TEMP=self.folder.name))
        try:
            self.assertTrue(_until(lambda: os.path.exists(where) and os.path.getsize(where)))
            self.assertEqual(len(self._left()), 1)
        finally:
            parent.kill()
            parent.wait()
        with open(where) as handle:
            child = int(handle.read())
        self.assertTrue(_until(lambda: not crashlog_core.pid_alive(child)))
        self.assertTrue(_until(lambda: self._left() == []))


class _Unsendable(float):
    def __reduce__(self):
        raise TypeError("no")


if __name__ == "__main__":
    unittest.main()
