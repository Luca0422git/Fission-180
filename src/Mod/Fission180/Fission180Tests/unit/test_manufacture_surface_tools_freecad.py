# SPDX-License-Identifier: LGPL-2.1-or-later
"""The other half of test_manufacture_surface_freecad: every tool, the boundary, Stock to Leave,
the heights, Rest Machining, the program. A file of its own: the files run beside each other."""

import unittest

from Fission180Tests.unit import test_manufacture_surface_freecad as first


class ToolsInFreeCAD(first.SurfaceInFreeCAD):
    groups, least = "tools,limits,program", 100


if __name__ == "__main__":
    unittest.main()
