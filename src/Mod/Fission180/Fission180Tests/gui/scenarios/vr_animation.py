# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ANIMATION workspace in VR with a pretend headset (Luca, 2026-12-31, in the Quest 3: "animation
does not work in the headset"): entered from the ≡ menu, the ANIMATION TIMELINE on the X panel, Play,
the playhead, the storyboards' tabs, the menus and the tools with the right laser, left again. The
steps and what they check: Fission180Tests/gui/vr_animation_steps.py (quest_mode_gui.py runs the same
steps in Quest mode)."""

from Fission180Tests.gui import fake_xr, vr_animation_steps
from Fission180Tests.gui import harness as h

h.run("vr_animation", vr_animation_steps.steps(xr=fake_xr.FakeXR()), paced_by="state")
