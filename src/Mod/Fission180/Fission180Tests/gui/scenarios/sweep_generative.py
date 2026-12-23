# SPDX-License-Identifier: LGPL-2.1-or-later
"""The GENERATIVE DESIGN workspace's commands on a study with one kept body, each with nothing, a face and a body
selected, ended at once with Esc and with Enter (command_sweep.py)."""

import os

os.environ["FISSION180_GENERATIVE"] = "1"

from Fission180Tests.gui import command_sweep

command_sweep.run(
    "sweep_generative",
    ("gen_design",),
    ("nothing", "face", "body"),
    skip_groups=("INSPECT", "SELECT"),
    workspace="generative",
)
