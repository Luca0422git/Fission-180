# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every command of the design workspace's tabs in a new, empty design, ended at once with
Esc and with Enter: a beginner's first click (command_sweep.py says what must hold)."""

from Fission180Tests.gui import command_sweep

command_sweep.run(
    "sweep_empty_design",
    ("solid", "surface", "mesh", "sheet_metal", "plastic"),
    ("nothing",),
    design="empty",
)
