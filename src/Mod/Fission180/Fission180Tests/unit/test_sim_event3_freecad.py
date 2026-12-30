# SPDX-License-Identifier: LGPL-2.1-or-later
"""More of test_sim_studies_freecad.py: Event Simulation: parts that slide (beside the weight on a beam: together
they took 52 minutes on a full machine)."""

import unittest

from Fission180Tests.unit import test_sim_studies_freecad as first


@unittest.skipUnless(first._command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SimEvent3(first.Runs, unittest.TestCase):
    def test_parts_that_slide(self):
        self._steps("sim_event_check", "event", "slides")
        self._steps("sim_event_check", "event", "rough_slides", "flush")


if __name__ == "__main__":
    unittest.main()
