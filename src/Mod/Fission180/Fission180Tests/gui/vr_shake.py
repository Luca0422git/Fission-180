# SPDX-License-Identifier: LGPL-2.1-or-later
"""A hand that shakes, for the pretend controllers (vr_drive.Hands.shake) and the laser's unit tests.

What a held controller's aim does (no Qt, no FreeCAD; the same every run):
- tremor: 8 to 12 shakes a second. Three sines each way, together at most TREMOR_DEG to a side
  (physiological tremor of the outstretched hand lies at 8 to 12 Hz: Elble and Koller, "Tremor",
  1990; a controller's aim angle of about 0.3 degrees is the brief's number);
- drift: DRIFT_DEG, slower than one sway a second: the arm itself;
- the trigger's jump: pulling it turns the controller by JUMP_DEG (down) while the finger closes,
  and the hand comes back over a fifth of a second ("the Heisenberg effect of spatial
  interaction": Bowman et al. 2001; Wolf et al., CHI 2020). It starts with the pull, before the
  button counts as pressed;
- the hand's place moves too, by TREMOR_M.
"""

import math

TREMOR_DEG = 0.3
DRIFT_DEG = 0.1
JUMP_DEG = 0.8
TREMOR_M = 0.0004
PULL_S = 0.07  # the trigger goes from open to closed in this time
BACK_S = 0.2
_WAVES = ((8.3, 0.45), (10.1, 0.35), (11.7, 0.2))  # (Hz, share)
_PHASES = ((0.4, 2.1, 4.0), (1.7, 5.2, 0.9), (3.3, 0.2, 2.6))


def tremor(t, way):
    """-1..1: the tremor to one side (way 0: left-right, 1: up-down, 2: the hand's place)."""
    return sum(
        share * math.sin(2 * math.pi * hz * t + phase)
        for (hz, share), phase in zip(_WAVES, _PHASES[way % 3])
    )


def drift(t, way):
    return math.sin(2 * math.pi * 0.37 * t + 1.3 * way) * 0.6 + math.sin(2 * math.pi * 0.83 * t + way) * 0.4


def jump(since):
    """0..1: how far the trigger's pull has turned the controller, `since` seconds after it began."""
    if since < 0:
        return 0.0
    if since <= PULL_S:
        return math.sin(math.pi / 2 * since / PULL_S)
    return max(0.0, 1.0 - (since - PULL_S) / BACK_S)


def aim(t, since_pull=-1.0):
    """(yaw, pitch) in degrees the aim is off at time t."""
    return (
        TREMOR_DEG * tremor(t, 0) + DRIFT_DEG * drift(t, 0),
        TREMOR_DEG * tremor(t, 1) + DRIFT_DEG * drift(t, 1) - JUMP_DEG * jump(since_pull),
    )


def place(t):
    """How far the hand itself is off (metres)."""
    return tuple(TREMOR_M * tremor(t, k) for k in (2, 0, 1))


def pull(since):
    """The trigger's own value (0..1) `since` seconds after the finger began."""
    return min(max(since / PULL_S, 0.0), 1.0)
