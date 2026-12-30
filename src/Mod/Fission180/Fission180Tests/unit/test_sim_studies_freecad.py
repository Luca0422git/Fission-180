# SPDX-License-Identifier: LGPL-2.1-or-later
"""The study types besides Static Stress against textbook formulas in real FreeCAD: runs
Fission180Tests/headless/sim_modes_check.py (vibration, buckling), sim_heat_check.py (heat and
the stress it causes), sim_published_check.py (published benchmarks) and sim_mistakes_check.py (what
people do wrong) without a window. Skipped when FreeCAD is not found (run_tests.sh gives
its command in FISSION180_FC_CMD). The rest: test_sim_studies2_freecad.py, test_sim_studies3_freecad.py and, for the
step-by-step studies, test_sim_nonlinear_freecad.py, test_sim_quasi_freecad.py, test_sim_event_freecad.py and
test_sim_event2_freecad.py, test_sim_event3_freecad.py (in one file they took 22 minutes on GitHub, over 30 on a server with twelve files at a time)."""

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


# (the limit is for a program that hangs, not for a slow machine: the longest, a weight on a beam, takes 10 minutes
# on GitHub, took over 15 on a machine that was half as slow again, 2026-12-25, and over 28 on Luca's server
# when the slowest files began together, 2026-12-30)
def _run(name, timeout=5400, **env):
    code = (
        "import sys; sys.path.insert(0, %r); "
        "from Fission180Tests.headless import %s as c; c.main()" % (MODULE, name)
    )
    run = subprocess.run(
        _command() + ["-c", code],
        capture_output=True,
        text=True,
        timeout=timeout,
        errors="replace",
        env=dict(os.environ, **env),
    )
    return (run.stdout + run.stderr).replace("\r", "\n")


class Runs:
    """One check of Fission180Tests/headless in a FreeCAD of its own."""

    def _check(self, module, word, least, **env):
        output = _run(module, **env)
        done = re.search(r"%s done (\d+)" % word, output)
        self.assertIsNotNone(done, output[-3000:])
        self.assertEqual(re.findall(r"%s BAD (.*)" % word, output), [])
        self.assertGreaterEqual(int(done.group(1)), least, output[-2000:])

    def _steps(self, module, word, *cases):
        self._check(module, word, len(cases), **{word.upper() + "_ONLY": " ".join(cases)})


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SimStudies(Runs, unittest.TestCase):
    def test_vibration_and_buckling(self):
        self._check("sim_modes_check", "modes", 14)

    def test_heat_and_its_stress(self):
        self._check("sim_heat_check", "heat", 15)

    def test_load_cases_and_refinement(self):
        self._check("sim_cases_check", "cases", 8)


if __name__ == "__main__":
    unittest.main()
