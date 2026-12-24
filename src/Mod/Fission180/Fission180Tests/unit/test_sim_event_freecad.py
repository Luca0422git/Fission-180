# SPDX-License-Identifier: LGPL-2.1-or-later
"""More of test_sim_studies_freecad.py: Event Simulation: parts that fly, hit and drop."""

import unittest

from Fission180Tests.unit import test_sim_studies_freecad as first


@unittest.skipUnless(first._command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SimEvent(first.Runs, unittest.TestCase):
    def test_what_the_solver_makes_of_an_event(self):
        self._check("sim_event_solver_check", "event solver", 4)

    def test_parts_that_fly_and_hit(self):
        self._steps("sim_event_check", "event", "throw", "wall", "spun", "sudden")

    def test_parts_that_yield_and_bounce(self):
        self._steps("sim_event_check", "event", "crushed", "thin", "ball")

    def test_a_drop_test(self):
        self._steps("sim_event_check", "event", "dropped", "lands_flat", "used", "rubs")
        self._steps("sim_event_check", "event", "misses", "misses_alone", "starts")

    def test_an_ai_drops_a_part(self):
        self._check("sim_event_ai_check", "event ai", 35)


if __name__ == "__main__":
    unittest.main()
