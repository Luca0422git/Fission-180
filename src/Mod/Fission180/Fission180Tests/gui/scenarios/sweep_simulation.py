# SPDX-License-Identifier: LGPL-2.1-or-later
"""The SIMULATION workspace's commands before anything is set up in it, each with nothing, a face and
a body selected, ended at once with Esc and with Enter (command_sweep.py)."""

from Fission180Tests.gui import command_sweep

command_sweep.run(
    "sweep_simulation",
    ("sim_setup", "sim_results"),
    ("nothing", "face", "body"),
    skip_groups=("INSPECT", "SELECT"),
    workspace="simulation",
)
