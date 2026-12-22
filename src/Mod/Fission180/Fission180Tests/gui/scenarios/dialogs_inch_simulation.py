# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialogs of the SIMULATION workspace in a design in inches: nothing in them says millimetres, and
their value boxes start with round numbers of inches (inch_dialogs.py)."""

from Fission180Tests.gui import inch_dialogs

inch_dialogs.run(
    "dialogs_inch_simulation",
    ("sim_setup", "sim_results"),
    ("nothing", "face", "body"),
    skip_groups=("INSPECT", "SELECT"),
    workspace="simulation",
)
