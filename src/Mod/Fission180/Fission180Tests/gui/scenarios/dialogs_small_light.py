# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialogs of the SURFACE and MESH tabs on a 1024 x 640 window in the light look: OK and Cancel in
sight, no text cut off, every button readable (dialog_sizes.py)."""

from Fission180Tests.gui import dialog_sizes

dialog_sizes.run("dialogs_small_light", ("surface", "mesh"), "light", skip_groups=("CONSTRUCT", "INSPECT", "ASSEMBLE"))
