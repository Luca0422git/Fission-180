# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which outcomes of Generative Design count, in real FreeCAD without a window (what an independent review found):
Fission180Tests/headless/generative_limits.py. Skipped when FreeCAD is not found (run_tests.sh gives its command in
FISSION180_FC_CMD)."""

import unittest

from Fission180Tests.unit.test_configurations_freecad import _Check, _command


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class GenerativeLimits(_Check, unittest.TestCase):
    module, words, least = "generative_limits", "generative", 80


if __name__ == "__main__":
    unittest.main()
