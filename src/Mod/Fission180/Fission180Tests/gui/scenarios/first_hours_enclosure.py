# SPDX-License-Identifier: LGPL-2.1-or-later
"""A beginner's sheet metal enclosure, to a DXF and a drawing (enclosure_steps.py)."""

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import enclosure_steps as e

b.beginner()
typed = (("100", "60"), "30", "10", "3")
walk = e.Walk("enclosure", "Millimeter", typed, (100, 60, 30, 10, 3), 1.0, ("1 mm", "1.00"))
e.scenario("first_hours_enclosure", walk)
