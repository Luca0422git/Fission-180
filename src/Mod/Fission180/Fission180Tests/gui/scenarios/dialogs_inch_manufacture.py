# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialogs of MANUFACTURE in a design in inches: nothing in them says millimetres, and
their value boxes start with round numbers of inches (inch_dialogs.py)."""

from Fission180Tests.gui import inch_dialogs

inch_dialogs.run(
    "dialogs_inch_manufacture",
    ("cam_milling",),
    ("nothing", "face"),
    skip_groups=("INSPECT", "SELECT"),
    workspace="manufacture",
    skip=("Tool Library",),  # (a tool is shown in its own units: a 6 mm mill stays one)
)
