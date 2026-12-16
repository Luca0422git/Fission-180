# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR app with a pretend headset (Fission180Tests/gui/fake_xr.py: the compiled module's
calls in Python): the VR command starts VR, frames run (every frame begun is shown), the grips
move and zoom the world and it snaps to exactly 1:1, reset, the ≡ short press / long hold rule,
X / Y / the left trigger, a layer that raises is switched off while VR runs on, VR survives
leaving the View workspace, the command / View's button / Esc / Close VR end it. The steps and
what they check: Fission180Tests/gui/vr_app_steps.py (xr_check.sh's vr_gui.py runs the same steps
with the real module and Monado's simulated headset, and looks at the pictures too)."""

from Fission180Tests.gui import fake_xr, vr_app_steps
from Fission180Tests.gui import harness as h

h.run("vr_app", vr_app_steps.steps(xr=fake_xr.FakeXR()), paced_by="state")
