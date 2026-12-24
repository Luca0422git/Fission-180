# SPDX-License-Identifier: LGPL-2.1-or-later
"""More of test_sim_studies_freecad.py: Nonlinear Static Stress and Injection Molding."""

import glob
import os
import re
import unittest

from Fission180Tests.unit import test_sim_studies_freecad as first


class EveryCaseIsRun(unittest.TestCase):
    """(needs no FreeCAD)"""

    def test_no_case_is_forgotten(self):
        here = ""
        for path in glob.glob(os.path.join(first.HERE, "test_sim_*_freecad.py")):
            with open(path, encoding="utf-8") as handle:
                here += handle.read()
        for module in ("sim_nonlinear_check", "sim_quasi_check", "sim_event_check"):
            path = os.path.join(first.MODULE, "Fission180Tests", "headless", module + ".py")
            with open(path, encoding="utf-8") as handle:
                cases = re.findall(r"^@case\ndef (\w+)", handle.read(), re.M)
            self.assertTrue(cases, module)
            calls = " ".join(re.findall(r'_steps\(\s*"%s"([^)]*)\)' % module, here))
            self.assertEqual([c for c in cases if '"%s"' % c not in calls], [], module)


@unittest.skipUnless(first._command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SimNonlinear(first.Runs, unittest.TestCase):
    def test_large_bending(self):
        self._steps("sim_nonlinear_check", "nonlinear", "elastica", "rolled", "swings")

    def test_yielding_and_rubber(self):
        self._steps("sim_nonlinear_check", "nonlinear", "bent_past_yield", "stretched", "ball_gives_way", "rubber")

    def test_contacts_that_open_and_using_it(self):
        self._steps("sim_nonlinear_check", "nonlinear", "pressed", "leaves", "used", "loose")

    def test_parts_that_turn_and_slide(self):
        self._steps(
            "sim_nonlinear_check", "nonlinear", "shaft_turns", "leaves_slide", "slides_far", "stays_on_its_curve"
        )

    def test_a_shaft_in_a_ring(self):
        self._steps("sim_nonlinear_check", "nonlinear", "shaft_in_a_ring", "pin_in_a_ring", "round_faces_fit")

    def test_loads_on_what_is_held(self):
        self._steps("sim_nonlinear_check", "nonlinear", "pushed_where_held", "swings_unheld")

    def test_an_ai_follows_a_part_step_by_step(self):
        self._check("sim_nonlinear_ai_check", "nonlinear ai", 50)

    def test_injection_molding(self):
        self._check("sim_molding_check", "molding", 18)


if __name__ == "__main__":
    unittest.main()
