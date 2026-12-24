# SPDX-License-Identifier: LGPL-2.1-or-later
"""More of test_sim_studies_freecad.py: Quasi-Static Event Simulation."""

import unittest

from Fission180Tests.unit import test_sim_studies_freecad as first


@unittest.skipUnless(first._command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SimQuasi(first.Runs, unittest.TestCase):
    def test_parts_that_rub_and_push(self):
        self._steps("sim_quasi_check", "quasi", "friction", "pin_pushes", "turned", "rigid_slider")

    def test_parts_that_press(self):
        self._steps("sim_quasi_check", "quasi", "glued", "used", "pressed", "edge_on")
        self._steps("sim_quasi_check", "quasi", "press_fits_refused", "ring_fits")

    def test_parts_that_move(self):
        self._steps("sim_quasi_check", "quasi", "bent_onto", "moved_only", "thrown")
        self._steps("sim_quasi_check", "quasi", "leaves", "rounded_edges", "went_in", "misses", "stopped")

    def test_an_ai_pushes_parts_together(self):
        self._check("sim_quasi_ai_check", "quasi ai", 45)


if __name__ == "__main__":
    unittest.main()
