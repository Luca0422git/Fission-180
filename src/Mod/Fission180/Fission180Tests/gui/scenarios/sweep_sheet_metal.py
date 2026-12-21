# SPDX-License-Identifier: LGPL-2.1-or-later
"""The SHEET METAL tab's own commands, each with nothing, a face, a sketch and a body selected, ended at
once with Esc and with Enter (command_sweep.py says what must hold)."""

from Fission180Tests.gui import command_sweep

command_sweep.run(
    "sweep_sheet_metal",
    ("sheet_metal",),
    ("nothing", "face", "sketch", "body"),
    skip_groups=("ASSEMBLE", "CONSTRUCT", "INSPECT", "INSERT", "SELECT"),
)
