# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialogs of the SHEET METAL and PLASTIC tabs in a design in inches: nothing in them says millimetres, and
their value boxes start with round numbers of inches (inch_dialogs.py)."""

from Fission180Tests.gui import inch_dialogs

inch_dialogs.run(
    "dialogs_inch_sheet",
    ("sheet_metal", "plastic"),
    ("nothing", "face", "edge"),
    skip_groups=("CONSTRUCT", "INSPECT", "ASSEMBLE", "INSERT"),
)
