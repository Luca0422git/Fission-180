# SPDX-License-Identifier: LGPL-2.1-or-later
"""The MANUFACTURE workspace's commands before anything is set up in it, each with nothing, a face and
a body selected, ended at once with Esc and with Enter (command_sweep.py)."""

from Fission180Tests.gui import command_sweep

command_sweep.run(
    "sweep_manufacture",
    ("cam_milling",),
    ("nothing", "face", "body"),
    skip_groups=("INSPECT", "SELECT"),
    workspace="manufacture",
)
