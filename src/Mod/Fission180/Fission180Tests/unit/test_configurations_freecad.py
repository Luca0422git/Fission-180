# SPDX-License-Identifier: LGPL-2.1-or-later
"""Configurations in real FreeCAD (fission180/configurations.py, gap G-66), without a window:
Fission180Tests/headless/configurations_check.py, configurations_matrix_check.py (every aspect with
every tool, undone, saved, opened) and configurations_search_check.py (random switching, compared
with designs built fresh), configurations_later_check.py (a form body, a study, a drawing).
Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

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


class _Check:
    module, words, least = "", "", 0

    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import %s as c; c.main()" % (MODULE, cls.module)
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=getattr(cls, "seconds", 900))
        cls.output = (run.stdout + run.stderr).replace("\r", "\n")

    def test_every_case_ran(self):
        done = re.search(r"%s done (\d+)" % self.words, self.output)
        self.assertIsNotNone(done, self.output[-3000:])
        self.assertGreaterEqual(int(done.group(1)), self.least, self.output[-2000:])

    def test_every_check_passed(self):
        self.assertEqual(re.findall(r"%s BAD (.*)" % self.words, self.output), [])


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class Configurations(_Check, unittest.TestCase):
    module, words, least = "configurations_check", "configurations check", 259


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ConfigurationsMatrix(_Check, unittest.TestCase):
    module, words, least = "configurations_matrix_check", "configurations matrix", 345


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ConfigurationsSearch(_Check, unittest.TestCase):
    module, words, least = "configurations_search_check", "configurations search", 640


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ConfigurationsLater(_Check, unittest.TestCase):
    module, words, least = "configurations_later_check", "configurations later", 40


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ConfigurationsSheet(_Check, unittest.TestCase):
    module, words, least = "configurations_sheet_check", "configurations sheet", 100


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ConfigurationsSeries(_Check, unittest.TestCase):
    module, words, least = "configurations_series_check", "configurations series", 50


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ConfigurationsMore(_Check, unittest.TestCase):
    module, words, least = "configurations_more_check", "configurations more", 225


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ConfigurationsRows(_Check, unittest.TestCase):
    module, words, least = "configurations_rows_check", "configurations rows", 58


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ConfigurationsRepair(_Check, unittest.TestCase):
    module, words, least = "configurations_repair_check", "configurations repair", 54


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class ConfigurationsJudge(_Check, unittest.TestCase):
    module, words, least = "configurations_judge_check", "configurations judge", 90


if __name__ == "__main__":
    unittest.main()
