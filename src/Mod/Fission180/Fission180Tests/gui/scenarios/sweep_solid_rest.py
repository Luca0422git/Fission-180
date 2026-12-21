# SPDX-License-Identifier: LGPL-2.1-or-later
"""The SOLID tab's CONSTRUCT,INSPECT,INSERT,SELECT commands, each with nothing, a face, a sketch and a body selected,
ended at once with Esc and with Enter (command_sweep.py says what must hold)."""

from Fission180Tests.gui import command_sweep

command_sweep.run(
    "sweep_solid_rest", ("solid",), ("nothing", "face", "sketch", "body"), groups=("CONSTRUCT", "INSPECT", "INSERT", "SELECT",)
)
