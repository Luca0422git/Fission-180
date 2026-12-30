# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR app (VR beta) in a real FreeCAD window, with a pretend headset that draws.

Run by tools/fission180/xr_check.sh (stage 3b): FreeCAD on a virtual screen (GLX), Monado as the
OpenXR runtime (its simulated headset and its null compositor: no screen, no GPU), and the module
Fission180XR built for this machine (FISSION180_XR_PATH):

    FISSION180_SMOKE_OUT=/dir FISSION180_XR_PATH=/build/dir FreeCAD vr_gui.py

The same steps as the GUI scenario vr_app (Fission180Tests/gui/vr_app_steps.py: the VR command
starts VR with the 400 x 200 x 100 mm design, frames run, the grips move and zoom the world and
it snaps to exactly 1:1, reset, the ≡ / X / Y / left trigger panel rule, a layer that raises is
switched off, VR survives leaving View, the command / View's button / Esc / Close VR end it), here
with the real module, and the pictures looked at: the left eye sees the design in the middle; the
void set to green turns the picture green; what the design shows in the headset (drag arrows,
plane squares ...: vr_scene_steps.py). The controllers are pretend ones (vr_input.TEST), so the
checks do not depend on what Monado's simulated controllers can do. Monado's simulated headset
has 128 x 128 pixels per eye (xr_check.sh asks for 256 x 256: OXR_VIEWPORT_SCALE_PERCENTAGE=200),
about 105 degrees wide, and looks straight ahead (not down at the floor grid).

FISSION180_TEST_VR_KEEP_MOVING=1: all of it with the picture kept moving while Fission computes (the
module's second thread; on by default on the Quest, off on a PC). vr_keep_gui.py checks that itself.

The result: vr.json in FISSION180_SMOKE_OUT ({"passed": ..., "checks": [...]}, what xr_check.sh
reads), vr-result.json beside it (the harness's own), the pictures as .ppm / .png.
"""

import json
import os
import sys

if os.environ.get("FISSION180_XR_PATH"):
    sys.path.insert(0, os.environ["FISSION180_XR_PATH"])

from Fission180Tests.gui import harness as h  # noqa: E402
from Fission180Tests.gui import vr_app_steps  # noqa: E402

RESULT = os.path.join(h.OUT_DIR, "vr.json")
_harness_write = h._write


def _write(partial):
    """The harness's result, and vr.json for xr_check.sh once the run is finished."""
    _harness_write(partial)
    if partial:
        return
    with open(RESULT, "w", encoding="utf-8") as handle:
        json.dump({"passed": bool(h.checks) and all(c["ok"] for c in h.checks), "checks": h.checks}, handle, indent=2)


h._write = _write


def a_module():
    import FreeCADGui as Gui

    from fission180 import vr_view

    try:
        Gui.activateWorkbench("Fission180Workbench")
    except Exception:
        pass
    if os.environ.get("FISSION180_TEST_VR_KEEP_MOVING"):
        from fission180 import vr_settings

        vr_settings.set_keep_moving(True)
    h.check("this build has the VR module", vr_view.available() and vr_view.XR_MODULE is None, sys.path[0])


h.run("vr", [a_module] + vr_app_steps.steps(xr=None, pictures=True), paced_by="state")
