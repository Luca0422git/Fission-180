# SPDX-License-Identifier: LGPL-2.1-or-later
"""Runs headless/red_step_users_check.py in real FreeCAD (FISSION180_FC_CMD)."""

import unittest

from Fission180Tests.unit.test_sim_studies_freecad import Runs, _command


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class RedStepUsers(Runs, unittest.TestCase):
    def test_what_builds_on_a_body_with_a_red_step_follows_it(self):
        self._check("red_step_users_check", "red step users", 1)


if __name__ == "__main__":
    unittest.main()
