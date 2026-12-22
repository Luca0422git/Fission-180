# SPDX-License-Identifier: LGPL-2.1-or-later
"""A beginner's sheet metal enclosure in inches (enclosure_steps.py)."""

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import enclosure_steps as e

b.beginner()
e.scenario("first_hours_enclosure_inch", e.Walk("enclosure-inch", "Inch", ("4", "2.5"), "1.25", "3/8", "1/8"))
