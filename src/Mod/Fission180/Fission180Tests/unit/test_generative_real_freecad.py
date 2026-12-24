# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generative Design with the real optimizer, mesher and Static Stress study, one outcome a test:
Fission180Tests/headless/generative_real_check.py. Skipped when FreeCAD is not found (run_tests.sh gives its command in
FISSION180_FC_CMD).

Only the smallest always runs: a part of one given weight on coarse cubes. It goes all the real way: the search, the body, its mesh, the
Static Stress study, the solid in the design, saved and opened again. The other eight take from three to twenty-five minutes each and run
when FISSION180_LONG=1 is set:

    FISSION180_LONG=1 tools/fission180/run_tests.sh --freecad <FreeCAD>"""

import os
import unittest

from Fission180Tests.unit.test_configurations_freecad import _Check, _command


def _long(case):
    """A test that only a long run has; elsewhere it says so."""
    why = "FreeCAD not given (FISSION180_FC_CMD)" if not _command() else "a long test: %s runs with FISSION180_LONG=1" % case.__name__
    if not _command() or os.environ.get("FISSION180_LONG") != "1":
        print("generative real: %s skipped (%s)" % (case.__name__, why), flush=True)
        return unittest.skip(why)(case)
    return case


class _Outcome(_Check):
    module, words, least, name = "generative_real_check", "generative real", 12, ""
    seconds = 2400  # (one took 1130 s on a machine with nothing else to do)

    @classmethod
    def setUpClass(cls):
        os.environ["FISSION180_GENERATIVE_OUTCOME"] = cls.name
        try:
            super().setUpClass()
        finally:
            del os.environ["FISSION180_GENERATIVE_OUTCOME"]


@_long
class Unrestricted(_Outcome, unittest.TestCase):
    name = "free"


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class Smallest(_Outcome, unittest.TestCase):
    name, least = "small", 11


@_long
class Stiffest(_Outcome, unittest.TestCase):
    name = "stiff"


@_long
class OwnWeight(_Outcome, unittest.TestCase):
    name, least = "gravity", 7


@_long
class Print(_Outcome, unittest.TestCase):
    name = "print"


@_long
class Mill(_Outcome, unittest.TestCase):
    name = "mill"


@_long
class CutterReach(_Outcome, unittest.TestCase):
    name, least = "reach", 6


@_long
class Cut(_Outcome, unittest.TestCase):
    name = "cut"


@_long
class TwoInOneGo(_Outcome, unittest.TestCase):
    name = "pair"


if __name__ == "__main__":
    unittest.main()
