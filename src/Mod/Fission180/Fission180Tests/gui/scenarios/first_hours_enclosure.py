# SPDX-License-Identifier: LGPL-2.1-or-later
"""A beginner's sheet metal enclosure in millimetres (enclosure_steps.py)."""

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import enclosure_steps as e

b.beginner()
e.scenario("first_hours_enclosure", e.Walk("enclosure", "Millimeter", ("100", "60"), "30", "10", "3"))
