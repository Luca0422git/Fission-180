# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Machining Boundary's half of manufacture_limits_check (test_manufacture_limits_freecad has
the rest). A file of its own: the files run beside each other."""

import unittest

from Fission180Tests.unit import test_manufacture_limits_freecad as first


class BoundaryInFreeCAD(first.LimitsInFreeCAD):
    groups, least = "boundary", 110


if __name__ == "__main__":
    unittest.main()
