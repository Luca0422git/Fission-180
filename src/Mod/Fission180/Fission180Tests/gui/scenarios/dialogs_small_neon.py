# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialogs of the SHEET METAL and PLASTIC tabs on a 1024 x 640 window in the neon look: OK and Cancel in
sight, no text cut off, every button readable (dialog_sizes.py)."""

from Fission180Tests.gui import dialog_sizes

dialog_sizes.run("dialogs_small_neon", ("sheet_metal", "plastic"), "neon", skip_groups=("CONSTRUCT", "INSPECT", "ASSEMBLE"))
