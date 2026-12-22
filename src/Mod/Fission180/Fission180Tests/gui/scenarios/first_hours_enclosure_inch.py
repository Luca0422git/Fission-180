# SPDX-License-Identifier: LGPL-2.1-or-later
"""A beginner's sheet metal enclosure in inches, to a DXF and a drawing (enclosure_steps.py)."""

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import enclosure_steps as e

b.beginner()
typed = (("4", "2.5"), "1.25", "3/8", "1/8")
numbers = (4, 2.5, 1.25, 0.375, 0.125)
walk = e.Walk("enclosure-inch", "Inch", typed, numbers, 0.06, ("0.06 in", "0.060"))
e.scenario("first_hours_enclosure_inch", walk)
