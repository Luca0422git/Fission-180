# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generative Design with the real optimizer, mesher and Static Stress study, one outcome a test (about three minutes each):
Fission180Tests/headless/generative_real_check.py. Skipped when FreeCAD is not found (run_tests.sh gives its command in
FISSION180_FC_CMD)."""

import os
import unittest

from Fission180Tests.unit.test_configurations_freecad import _Check, _command


class _Outcome(_Check):
    module, words, least, name = "generative_real_check", "generative real", 12, ""

    @classmethod
    def setUpClass(cls):
        os.environ["FISSION180_GENERATIVE_OUTCOME"] = cls.name
        try:
            super().setUpClass()
        finally:
            del os.environ["FISSION180_GENERATIVE_OUTCOME"]


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class Unrestricted(_Outcome, unittest.TestCase):
    name = "free"


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class Stiffest(_Outcome, unittest.TestCase):
    name = "stiff"


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class OwnWeight(_Outcome, unittest.TestCase):
    name, least = "gravity", 7


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class Print(_Outcome, unittest.TestCase):
    name = "print"


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class Mill(_Outcome, unittest.TestCase):
    name = "mill"


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class CutterReach(_Outcome, unittest.TestCase):
    name, least = "reach", 6


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class Cut(_Outcome, unittest.TestCase):
    name = "cut"


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class TwoInOneGo(_Outcome, unittest.TestCase):
    name = "pair"


if __name__ == "__main__":
    unittest.main()
