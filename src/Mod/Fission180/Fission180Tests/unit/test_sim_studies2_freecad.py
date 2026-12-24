# SPDX-License-Identifier: LGPL-2.1-or-later
"""More of test_sim_studies_freecad.py: shaking, printed bodies, heat over time, what people do wrong."""

import unittest

from Fission180Tests.unit import test_sim_studies_freecad as first


@unittest.skipUnless(first._command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SimStudies2(first.Runs, unittest.TestCase):
    def test_shaking_and_a_tightened_wire(self):
        self._check("sim_shake_check", "shake", 5)

    def test_printed_bodies(self):
        self._check("sim_print_check", "print", 6)

    def test_heat_over_time(self):
        self._check("sim_time_check", "time", 7)

    def test_what_people_do_wrong(self):
        self._check("sim_mistakes_check", "mistakes", 14)


if __name__ == "__main__":
    unittest.main()
