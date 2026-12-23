# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialogs of the GENERATIVE DESIGN workspace in a design in inches: nothing in them says millimetres, and their
value boxes start with round numbers of inches (inch_dialogs.py)."""

import os

os.environ["FISSION180_GENERATIVE"] = "1"

from Fission180Tests.gui import inch_dialogs

inch_dialogs.run(
    "dialogs_inch_generative",
    ("gen_design",),
    ("nothing", "body"),
    skip_groups=("INSPECT", "SELECT"),
    workspace="generative",
    least=6,
)
